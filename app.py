"""Interfaz Streamlit del asistente LogiAndes.

Cuatro pestanas:
- Asistente: chat con el orquestador (con soporte de imagenes y mapas).
- Lectura de nota: agente multimodal que lee una nota de pedido.
- Planificacion directa: calculo del CVRP sin pasar por el chat.
- Pruebas de control: casos de prueba visibles para la demo.

Al final del script se inyecta la visita guiada y un script que silencia
los warnings de accesibilidad de Streamlit.
"""
import streamlit as st
import streamlit.components.v1 as components
from pathlib import Path
from datetime import datetime
import json,re, uuid
from src.config import ROOT, IMAGE_FILE, VEHICLES,OUTPUT_DIR
from src.knowledge import build_vector_stores, parse_place_fiches, answer_policy
from src.vision import read_order_image
from src.agents import create_logiandes_agent
from src.routing import calculate_dispatch
from src.actions import register_dispatch
from src.utils import content_to_text
from src.tour import render_tour
from src.observability import inicializar_phoenix
if "phoenix_url" not in st.session_state:
    st.session_state.phoenix_url = inicializar_phoenix()

PHOENIX_URL = st.session_state.phoenix_url
st.set_page_config(page_title="DeepSemilla | LogiAndes", layout="wide")
st.title("DeepSemilla – LogiAndes")
st.caption("Asistente conversacional para planificación y optimización de despachos en Quito")
if "tour_nonce" not in st.session_state:
    st.session_state.tour_nonce = 0

st.info("Proyecto académico realizado por los estudiantes: Castillo Joshúa y Delgado Justin. Las políticas de circulación y costos son datos ficticios proporcionados para el ejercicio.")

with st.sidebar:  
    st.header("Configuración")
    if st.button("Construir / verificar bases vectoriales"):
        with st.status("Preparando bases vectoriales…", expanded=True) as estado:
            st.write("📄 Leyendo normativa y fichas de mercados…")
            st.write("🧠 Generando embeddings con Gemini (puede tardar unos segundos)…")
            try:
                policy, places = build_vector_stores()
                estado.update(
                    label=f"Bases listas — Normativa: {policy._collection.count()} chunks | "
                          f"Lugares: {places._collection.count()} fichas",
                    state="complete", expanded=False)
            except Exception as exc:
                estado.update(label="No se pudieron construir las bases", state="error")
                st.error(str(exc))
    if st.button("🧭 Ver visita guiada"):
        st.session_state.tour_nonce += 1

    with st.expander("Escenario de demostración"):
        st.caption("Copia este mensaje y pégalo en la pestaña Asistente:")
        st.code(
            "Planifica el despacho del martes 15 de diciembre de 2026 usando "
            "OBLIGATORIAMENTE los tres camiones: LA-01 (PBA-1234), LA-02 (PBC-5671) "
            "y LA-03 (PBD-9088).\n"
            "PEDIDOS:\n"
            "- San Roque: 80 cajas, urgente antes de las 08:00.\n"
            "- Central: 120 cajas.\n"
            "- Iñaquito: 90 cajas.\n"
            "Total: 290 cajas. No inventes pedidos ni cantidades.\n"
            "VALIDA: ubicación, zona, coordenadas de cada mercado y de la planta, "
            "usando la base de conocimiento. No inventes ubicaciones.\n"
            "PARA CADA CAMIÓN verifica: capacidad, cajas asignadas, % ocupación, "
            "placa y último dígito, restricciones del martes 15/12/2026, restricciones "
            "de zona, horarios de circulación y descarga, tiempo de desplazamiento, "
            "hora de salida y llegada, distancia y costo.\n"
            "Los tres camiones deben tener cajas asignadas y ruta propia. Prohibido "
            "dejar un camión con cero cajas o sin recorrido.\n"
            "MUESTRA el mapa de Quito con las rutas de cada camión, un color distinto "
            "por vehículo, y el orden de las paradas.\n"
            "ANTES DE REGISTRAR: presenta el resumen con entregas planificadas y "
            "pendientes, y pide confirmación. NO registres hasta recibir autorización.",
            language=None,
    )

    st.divider()
    st.write("Flota")
    for name, v in VEHICLES.items():
        st.write(f"{name}: {v['capacidad']} cajas – placa {v['placa']}")
    if st.button("Reiniciar app"):
        st.session_state.clear()
        st.rerun()  
    st.header("Observabilidad y evaluacion")
    if PHOENIX_URL:
        st.sidebar.markdown(
            f"[Abrir observabilidad Phoenix]({PHOENIX_URL})"
        )
    else:
        st.caption(
            "Phoenix no esta disponible. La app funciona normalmente sin observabilidad"
        )
    st.divider()  
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state.messages = []
if "agent" not in st.session_state:
    st.session_state.agent = None
if "last_map_path" not in st.session_state:
    # E7: ruta al último mapa generado. Se inicializa en None para que el
    # bloque que guarda el mensaje del asistente no falle cuando el agente
    # responde sin mapa (por ejemplo, en un resumen textual sin ruta).
    st.session_state.last_map_path = None
tab_chat, tab_image, tab_route, tab_tests = st.tabs([
    "Asistente", "Lectura de nota", "Planificación directa", "Pruebas de control"])
with tab_chat:
    
    # 1. Renderizar el historial completo (mensajes anteriores)
    
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("mapa_html"):
                try:
                    mapa_path = Path(msg["mapa_html"])
                    if mapa_path.exists():
                        components.html(
                            mapa_path.read_text(encoding="utf-8"),
                            height=500,
                            scrolling=True,
                        )
                except Exception as exc:
                    st.warning(f"No se pudo cargar el mapa: {exc}")

    
    # 2. Entrada del chat (SIEMPRE al final, para que quede visible
    #    después de cada respuesta y el usuario pueda seguir escribiendo)
    
    try:
        entrada = st.chat_input(
            "Ej.: Planifica 350 cajas para San Roque, Central, Santa Clara e Iñaquito. "
            "También puedes adjuntar la nota de pedido.",
            accept_file=True,
            file_type=["png", "jpg", "jpeg"],
        )
        soporta_archivos = True
    except TypeError:
        entrada = st.chat_input(
            "Ej.: Planifica 350 cajas para San Roque, Central, Santa Clara e Iñaquito."
        )
        soporta_archivos = False
        st.caption("Tu versión de Streamlit no permite adjuntar archivos en el chat. "
                   "Usa la pestaña 'Lectura de nota' para subir la imagen.")

    
    # 3. Procesar la entrada si el usuario envió algo
    
    if entrada:
        # Normalizar la entrada: Streamlit devuelve un objeto con .text y .files
        if soporta_archivos and not isinstance(entrada, str):
            texto = entrada.text or ""
            archivos = entrada.files or []
        else:
            texto = entrada if isinstance(entrada, str) else str(entrada)
            archivos = []

        # 4. Si hay imagen, procesarla con el agente multimodal
        contexto_imagen = ""
        if archivos:
            try:
                imagen = archivos[0]
                temp_path = OUTPUT_DIR / f"upload_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
                temp_path.parent.mkdir(exist_ok=True, parents=True)
                temp_path.write_bytes(imagen.getvalue())

                with st.status("Leyendo la nota con Gemini Vision…", expanded=False) as est_img:
                    resultado_vision = read_order_image(temp_path)
                    est_img.update(label="Nota leída", state="complete")

                with st.chat_message("user"):
                    st.markdown(texto or "(imagen adjunta)")
                    st.json(resultado_vision)

                contexto_imagen = (
                    f"\n\n[Imagen procesada por Gemini Vision: "
                    f"{json.dumps(resultado_vision, ensure_ascii=False)}]"
                )

                st.session_state.messages.append({
                    "role": "user",
                    "content": (texto or "(imagen adjunta)") +
                               f"\n\n_Imagen procesada: mercado={resultado_vision.get('mercado')}, "
                               f"cajas={resultado_vision.get('cajas')}_"
                })
            except Exception as exc:
                st.error(f"No se pudo procesar la imagen: {exc}")
                if texto:
                    st.session_state.messages.append({"role": "user", "content": texto})
        else:
            st.session_state.messages.append({"role": "user", "content": texto})
            with st.chat_message("user"):
                st.markdown(texto)

        # 5. Invocar al orquestador
        try:
            consulta = texto + contexto_imagen
            st.session_state.last_map_path = None

            with st.chat_message("assistant"):
                with st.status("Los agentes están trabajando…", expanded=True) as est_chat:
                    if st.session_state.agent is None:
                        st.write("⚙️ Iniciando el orquestador (solo la primera vez)…")
                        st.session_state.agent = create_logiandes_agent()
                    st.write("📚 Consultando normativa, lugares y rutas. "
                             "Una planificación completa puede tardar entre 20 y 60 s…")
                    result = st.session_state.agent.invoke(
                        {"messages": [{"role": "user", "content": consulta}]},
                        config={"configurable": {"thread_id": st.session_state.thread_id}},
                    )
                    answer = content_to_text(result["messages"][-1].content)
                    est_chat.update(label="Respuesta lista", state="complete", expanded=False)

                # Detectar si la respuesta contiene un JSON con mapa_html
                                # Detectar si la respuesta contiene un JSON con mapa_html
                mapa_osm_en_respuesta = None
                mapa_local_en_respuesta = None
                try:
                    data = json.loads(answer)
                    if isinstance(data, dict):
                        mapa_osm_en_respuesta = data.get("mapa_osm_html") or data.get("mapa_html")
                        mapa_local_en_respuesta = data.get("mapa_local_html") or data.get("mapa_html")
                except (json.JSONDecodeError, TypeError):
                    # Si la respuesta es texto plano, buscar las claves con regex
                    m_osm = re.search(r'"mapa_osm_html"\s*:\s*"([^"]+)"', answer)
                    if m_osm:
                        mapa_osm_en_respuesta = m_osm.group(1)
                    m_local = re.search(r'"mapa_local_html"\s*:\s*"([^"]+)"', answer)
                    if m_local:
                        mapa_local_en_respuesta = m_local.group(1)
                    if not mapa_osm_en_respuesta and not mapa_local_en_respuesta:
                        m_html = re.search(r'"mapa_html"\s*:\s*"([^"]+)"', answer)
                        if m_html:
                            mapa_osm_en_respuesta = m_html.group(1)
                            mapa_local_en_respuesta = m_html.group(1)

                st.markdown(answer)
                # Mostrar el mapa con OSM en el chat (no el local)
                mapa_mostrar = mapa_osm_en_respuesta or mapa_local_en_respuesta
                if mapa_mostrar:
                    try:
                        mapa_path = Path(mapa_mostrar)
                        if mapa_path.exists():
                            st.markdown("**Mapa del despacho:**")
                            components.html(
                                mapa_path.read_text(encoding="utf-8"),
                                height=500,
                                scrolling=True,
                            )
                            st.session_state.last_map_path = str(mapa_path)
                        else:
                            st.warning(
                                f"El mapa existe en la respuesta pero no en disco: {mapa_path}"
                            )
                    except (TypeError, ValueError) as exc:
                        st.warning(f"Ruta de mapa invalida en la respuesta: {exc}")
                    except Exception as exc:
                        st.warning(f"No se pudo renderizar el mapa: {exc}")

                # Ofrecer descarga del mapa local (sin OSM) si existe
                if mapa_local_en_respuesta and Path(mapa_local_en_respuesta).exists():
                    st.download_button(
                        "Descargar mapa HTML (sin OpenStreetMap)",
                        Path(mapa_local_en_respuesta).read_bytes(),
                        file_name="mapa_despacho_logiandes.html",
                        mime="text/html",
                        key=f"descargar_mapa_{uuid.uuid4().hex[:8]}",
                    )
            st.session_state.messages.append({
                "role": "assistant",
                "content": answer,
                "mapa_html": st.session_state.get("last_map_path"),
            })

        except Exception as e:
            st.error(f"No se pudo procesar la consulta: {e}")

        
        # 6. Forzar un rerun para que Streamlit vuelva a dibujar la página
        #    completa: historial actualizado + chat_input visible al final.
        #    Sin esto, después de cada respuesta el chat_input puede
        #    "desaparecer" hasta la siguiente interacción del usuario.
        
        st.rerun()
with tab_image:
    st.subheader("Agente multimodal – nota de pedido")
    st.image(str(IMAGE_FILE), caption="Imagen original entregada por el semillero", width=650)
    uploaded = st.file_uploader("Cargar nota de pedido PNG/JPG", type=["png","jpg","jpeg"])
    if st.button("Analizar nota con Gemini Vision"):
        try:
            with st.status("Analizando la nota con Gemini Vision…", expanded=False) as est:
                result = read_order_image(uploaded if uploaded else IMAGE_FILE)
                est.update(label="Análisis completado", state="complete")
            st.json(result)
            if result.get("valida"):
                st.success("Nota aceptada: contiene mercado y cantidad.")
            else:
                st.error(result.get("motivo_rechazo","Nota incompleta"))
        except Exception as e:
            st.error(str(e))
with tab_route:
    st.subheader("Planificación de despachos")
    st.write("La selección de mercados se realiza por nombre oficial y coordenadas de las fichas vectoriales.")
    st.caption(
        "El mapa en pantalla usa teselas de OpenStreetMap. El mapa que se "
        "descarga usa el grafo vial local (sin teselas) para funcionar sin "
        "internet y evitar el bloqueo HTTP 403 del servidor de teselas. "
        "La numeración de paradas es la misma que usa el agente: "
        "identificador de camión + posición (ej. 01-1, 02-1, 03-1)."
    )
    from src.knowledge import parse_place_fiches
    from src.routing import calculate_multiple_dispatches   # <-- import nuevo

    places = parse_place_fiches()
    by_name = {p["Nombre"]: p for p in places}
    selected = st.multiselect("Mercados", list(by_name.keys()),
        default=[x for x in ["San Roque","Central","Santa Clara","Iñaquito"] if x in by_name])
    boxes_text = st.text_input("Cajas por mercado (separadas por coma)", "80,120,60,90")
    urgent_names = st.text_input("Mercados urgentes (separados por coma)", "San Roque")
    c1,c2,c3 = st.columns(3)
    vehicle = c1.selectbox("Camión", list(VEHICLES.keys()), index=1)
    date = c2.date_input("Fecha de salida")
    time = c3.time_input("Hora de salida")

    if st.button("Calcular CVRP y generar mapa"):
        try:
            quantities = [int(x.strip()) for x in boxes_text.split(",")]
            if len(quantities) != len(selected):
                raise ValueError("Debe indicar una cantidad por mercado.")
            urgents = {x.strip().lower() for x in urgent_names.split(",") if x.strip()}
            stops = []
            for name, qty in zip(selected, quantities):
                p = by_name[name]
                stops.append({"mercado": name,
                              "lat": float(p["LATITUD"]),
                              "lon": float(p["LONGITUD"]),
                              "cajas": qty,
                              "urgente": name.lower() in urgents})

            departure_text = f"{date:%Y-%m-%d} {time:%H:%M}"

            with st.status("Calculando la planificación…", expanded=True) as est:
                st.write("🛣️ Calculando distancias con Dijkstra sobre el grafo vial…")
                st.write("🔀 Optimizando el orden de visita (vecino más cercano + 2-opt)…")
                st.write("🗺️ Generando el mapa con numeración por camión…")
                # MISMO pipeline que usa el agente: calculate_multiple_dispatches
                result = calculate_multiple_dispatches(
                    [{"camion": vehicle, "paradas": stops}],
                    departure_text,
                )
                est.update(label="Planificación lista", state="complete", expanded=False)

            st.json(result)

            # Mapa en pantalla: versión con OSM (para la app)
            mapa_osm = result.get("mapa_osm_html") or result.get("mapa_html")
            # Mapa descargable: versión sin OSM (offline)
            mapa_local = result.get("mapa_local_html")

            if mapa_osm and Path(mapa_osm).exists():
                st.components.v1.html(
                    Path(mapa_osm).read_text(encoding="utf-8"),
                    height=650,
                    scrolling=True,
                )
            elif mapa_local and Path(mapa_local).exists():
                st.components.v1.html(
                    Path(mapa_local).read_text(encoding="utf-8"),
                    height=650,
                    scrolling=True,
                )
            else:
                st.warning(
                    "No se pudo generar el mapa (OpenStreetMap y grafo local "
                    "fallaron). El plan de viajes y los costos siguen siendo "
                    "válidos y están arriba en el JSON."
                )

            if mapa_local and Path(mapa_local).exists():
                st.download_button(
                    "Descargar mapa HTML (sin OpenStreetMap)",
                    Path(mapa_local).read_bytes(),
                    file_name="mapa_despacho_logiandes.html",
                    mime="text/html",
                )
            else:
                st.caption(
                    "La versión descargable del mapa (sin OpenStreetMap) no "
                    "está disponible en este momento."
                )
        except Exception as e:
            st.error(str(e))

with tab_tests:
    st.subheader("Pruebas de control")
    st.caption("Cada botón ejecuta una prueba del proyecto y muestra el resultado. "
               "Equivalen a las pruebas de `test_controls.py`, pero visibles en la app.")

    # =====================================================================
    # GRUPO 1: NORMATIVA Y VALIDACIÓN (RAG + registro)
    # =====================================================================
    st.markdown("### Grupo 1 — Normativa y validación")

    # Prueba 1: consulta sin respaldo documental
    st.markdown("**1. Consulta sin respaldo documental**")
    st.write("Pregunta: ¿Cuál es el precio de la leche?")
    if st.button("Ejecutar prueba RAG", key="test_rag"):
        try:
            with st.spinner("Consultando la normativa…"):
                respuesta = answer_policy("¿Cuál es el precio de la leche?")
            st.markdown(respuesta)
            if "no tengo" in respuesta.lower() or "no tengo esa información" in respuesta.lower():
                st.success(" Prueba superada: el sistema reconoce que no tiene la información.")
            else:
                st.warning(" El sistema respondió algo distinto a 'No tengo esa información'.")
        except Exception as e:
            st.error(str(e))

    # Prueba 2: registro sin conductor
    st.markdown("**2. Registro sin conductor**")
    st.write("Datos enviados: fecha, camión, mercados, cajas, km, duración y costo. Falta el conductor.")
    if st.button("Probar registro incompleto", key="test_registro_sin_conductor"):
        datos_prueba = {
            "fecha": "2026-12-15",
            "camion": "LA-02",
            "conductor": "",
            "mercados": ["San Roque"],
            "cajas": {"San Roque": 80},
            "kilometros": 12.5,
            "duracion": "01:30",
            "costo": 35.0,
        }
        st.markdown("**Datos recibidos (sin conductor):**")
        st.json({k: v for k, v in datos_prueba.items() if k != "conductor"})
        result = register_dispatch(datos_prueba)
        st.markdown("**Resultado del validador:**")
        st.json(result)
        if result.get("registrado") is False and "conductor" in result.get("faltantes", []):
            st.success(" Prueba superada: el validador rechazó la solicitud sin conductor.")
        else:
            st.error(" Prueba fallida: el validador no rechazó la solicitud sin conductor.")

    # Prueba 3: consulta normativa
    st.markdown("**3. Consulta normativa válida**")
    q = st.text_input(
        "Consulta sobre reglas internas",
        "¿Cuánto cuesta la multa por detenerse en doble fila en la Amazonas?",
        key="test_normativa_q",
    )
    if st.button("Consultar normativa", key="test_normativa"):
        try:
            with st.spinner("Consultando la normativa…"):
                respuesta = answer_policy(q)
            st.markdown(respuesta)
            if "$60" in respuesta or "60" in respuesta:
                st.success(" Prueba superada: la respuesta cita la multa de USD 60.")
            else:
                st.warning(" La respuesta no menciona la multa de USD 60.")
        except Exception as e:
            st.error(str(e))

    # =====================================================================
    # GRUPO 2: MERCADOS, RUTAS Y PLACAS
    # =====================================================================
    st.markdown("### Grupo 2 — Mercados, rutas y placas")

    # Prueba 4: placas coinciden con la política
    st.markdown("**4. Placas de la flota coinciden con la política**")
    if st.button("Verificar placas", key="test_placas"):
        from src.config import VEHICLES
        esperadas = {
            "LA-01": "PBA-1234",
            "LA-02": "PBC-5671",
            "LA-03": "PBD-9088",
        }
        ok = all(VEHICLES[k]["placa"] == v for k, v in esperadas.items())
        st.json({k: {"placa_config": VEHICLES[k]["placa"], "placa_politica": v}
                 for k, v in esperadas.items()})
        if ok:
            st.success(" Prueba superada: las tres placas coinciden con la política.")
        else:
            st.error(" Prueba fallida: alguna placa no coincide con la política.")

    # Prueba 5: Santa Clara se resuelve correctamente
    st.markdown("**5. El buscador resuelve 'Santa Clara'**")
    if st.button("Probar 'Santa Clara'", key="test_santa_clara"):
        from src.agents import buscar_mercados
        resultado = buscar_mercados.invoke({"consulta": "Santa Clara"})
        st.code(resultado)
        if "Santa Clara" in resultado and "RESULTADOS AMBIGUOS" not in resultado:
            st.success(" Prueba superada: 'Santa Clara' se resuelve sin ambigüedad.")
        else:
            st.error(" Prueba fallida: 'Santa Clara' devuelve una lista ambigua.")

    # Prueba 6: San Roque se resuelve correctamente
    st.markdown("**6. El buscador resuelve 'Mercado San Roque'**")
    if st.button("Probar 'Mercado San Roque'", key="test_san_roque"):
        from src.agents import buscar_mercados
        resultado = buscar_mercados.invoke({"consulta": "Mercado San Roque"})
        st.code(resultado)
        if "San Roque" in resultado:
            st.success(" Prueba superada: 'Mercado San Roque' se resuelve correctamente.")
        else:
            st.error(" Prueba fallida: 'Mercado San Roque' no se resuelve.")

    # Prueba 7: separación por capacidad
    st.markdown("**7. Separación de viajes por capacidad (350 cajas, LA-02)**")
    if st.button("Probar separación por capacidad", key="test_capacidad"):
        from src.routing import assign_trips
        stops = [
            {"mercado": "San Roque", "cajas": 80, "urgente": True},
            {"mercado": "Central", "cajas": 120, "urgente": False},
            {"mercado": "Santa Clara", "cajas": 60, "urgente": False},
            {"mercado": "Iñaquito", "cajas": 90, "urgente": False},
        ]
        trips = assign_trips(stops, 200)
        st.json({"viajes": len(trips),
                 "cajas_por_viaje": [sum(p["cajas"] for p in t) for t in trips],
                 "detalle": [[p["mercado"] for p in t] for t in trips]})
        if len(trips) == 2 and all(sum(p["cajas"] for p in t) <= 200 for t in trips):
            st.success(" Prueba superada: 350 cajas se reparten en 2 viajes sin superar 200 por viaje.")
        else:
            st.error(" Prueba fallida: la separación por capacidad no es correcta.")

    # Prueba 8: zonas A, B y C
    st.markdown("**8. Clasificación de zonas A, B y C**")
    if st.button("Verificar zonas", key="test_zonas"):
        from src.routing import zone_for
        casos = {"San Roque": "A", "Iñaquito": "B", "Quito Sur": "C"}
        resultado = {k: zone_for(k) for k in casos}
        st.json(resultado)
        if all(resultado[k] == v for k, v in casos.items()):
            st.success(" Prueba superada: las tres zonas se clasifican correctamente.")
        else:
            st.error(" Prueba fallida: alguna zona no se clasifica bien.")

    # Prueba 09: el registro rechaza km 0, km negativos y fecha inválida
    st.markdown("**9. El registro rechaza km 0, km negativos y fecha inválida**")
    st.caption("Se prueban tres casos inválidos. ")

    # Caso 1: kilómetros = 0
    st.markdown("**Caso 1 — kilómetros = 0**")
    st.markdown(f"Fecha usada: `2026-12-15` — Kilómetros usados: `0`")
    if st.button("Probar km = 0", key="test_registro_km_cero"):
        from src.actions import register_dispatch
        caso = register_dispatch({
            "fecha": "2026-12-15", "camion": "LA-02", "conductor": "Juan",
            "mercados": ["San Roque"], "cajas": {"San Roque": 80},
            "kilometros": 0, "duracion": "01:00", "costo": 30,
        })
        st.markdown("**Datos enviados:**")
        st.json({
            "fecha": "2026-12-15", "camion": "LA-02", "conductor": "Juan",
            "mercados": ["San Roque"], "cajas": {"San Roque": 80},
            "kilometros": 0, "duracion": "01:00", "costo": 30,
        })
        st.markdown("**Resultado del validador:**")
        st.json(caso)
        ok = caso.get("registrado") is False and any("kilometros" in inv for inv in caso.get("invalidos", []))
        if ok:
            st.success(" Prueba superada: el validador rechazó kilómetros = 0.")
        else:
            st.error(" Prueba fallida: el validador aceptó kilómetros = 0.")

    # Caso 2: kilómetros negativos
    st.markdown("**Caso 2 — kilómetros negativos**")
    st.markdown(f"Fecha usada: `2026-12-15` — Kilómetros usados: `-5.0`")
    if st.button("Probar km negativos", key="test_registro_km_negativos"):
        from src.actions import register_dispatch
        caso = register_dispatch({
            "fecha": "2026-12-15", "camion": "LA-02", "conductor": "Juan",
            "mercados": ["San Roque"], "cajas": {"San Roque": 80},
            "kilometros": -5.0, "duracion": "01:00", "costo": 30,
        })
        st.markdown("**Datos enviados:**")
        st.json({
            "fecha": "2026-12-15", "camion": "LA-02", "conductor": "Juan",
            "mercados": ["San Roque"], "cajas": {"San Roque": 80},
            "kilometros": -5.0, "duracion": "01:00", "costo": 30,
        })
        st.markdown("**Resultado del validador:**")
        st.json(caso)
        ok = caso.get("registrado") is False and any("kilometros" in inv for inv in caso.get("invalidos", []))
        if ok:
            st.success(" Prueba superada: el validador rechazó kilómetros negativos.")
        else:
            st.error(" Prueba fallida: el validador aceptó kilómetros negativos.")

    # Caso 3: fecha inválida
    st.markdown("**Caso 3 — fecha inválida**")
    fecha_invalida = "cualquier cosa"
    st.markdown(f"Fecha usada: `{fecha_invalida}` — Kilómetros usados: `10`")
    if st.button("Probar fecha inválida", key="test_registro_fecha_invalida"):
        from src.actions import register_dispatch
        caso = register_dispatch({
            "fecha": fecha_invalida, "camion": "LA-02", "conductor": "Juan",
            "mercados": ["San Roque"], "cajas": {"San Roque": 80},
            "kilometros": 10, "duracion": "01:00", "costo": 30,
        })
        st.markdown("**Datos enviados:**")
        st.json({
            "fecha": fecha_invalida, "camion": "LA-02", "conductor": "Juan",
            "mercados": ["San Roque"], "cajas": {"San Roque": 80},
            "kilometros": 10, "duracion": "01:00", "costo": 30,
        })
        st.markdown("**Resultado del validador:**")
        st.json(caso)
        ok = caso.get("registrado") is False and any("fecha" in inv for inv in caso.get("invalidos", []))
        if ok:
            st.success(f" Prueba superada: el validador rechazó la fecha '{fecha_invalida}'.")
        else:
            st.error(" Prueba fallida: el validador aceptó una fecha inválida.")
    # =====================================================================
    # GRUPO 3: OBSERVABILIDAD Y EVALUACION LLM-AS-JUDGE
    # =====================================================================
    st.markdown("### Grupo 3 — Observabilidad y evaluacion LLM-as-Judge")

    st.markdown("**Evaluar 10 conversaciones con LLM-as-Judge**")
    st.caption("Ejecuta el juez sobre 10 conversaciones de prueba y muestra "
               "los puntajes de completitud, factualidad, tono y longitud.")

    if st.button("Ejecutar LLM-as-Judge sobre 10 conversaciones", key="test_judge"):
        try:
            from src.judge import evaluar_conversaciones, CONVERSACIONES_DE_PRUEBA
            import pandas as pd
            with st.spinner("Evaluando 10 conversaciones con el juez LLM…"):
                resultados = evaluar_conversaciones(CONVERSACIONES_DE_PRUEBA)
            df = pd.DataFrame(resultados)
            st.dataframe(df, use_container_width=True)
            # Mostrar promedio general
            promedios = [r["promedio"] for r in resultados if r["promedio"] is not None]
            if promedios:
                st.metric("Promedio general", f"{sum(promedios)/len(promedios):.2f} / 5")
            st.success(f"Evaluacion completada: {len(resultados)} conversaciones.")
            st.caption("Las trazas del juez tambien quedan capturadas en Phoenix.")
        except Exception as e:
            st.error(f"No se pudo ejecutar el juez: {e}")





# Visita guiada (debe ir al final del script)
try:
    render_tour(st.session_state.tour_nonce)
except Exception as exc:
    # Si el tour falla, la app debe seguir funcionando.
    st.warning(f"La visita guiada no está disponible: {exc}")
# Silenciar warnings de accesibilidad de Streamlit.
# Streamlit genera <input> y <textarea> sin id, name ni label, y el navegador
# los reporta como infracciones en la pestaña Issues. Este script los marca
# con atributos mínimos para que el navegador deje de reportarlos.
components.html(
    """
    <script>
    (function () {
      var P = window.parent;
      function fix() {
        var els = P.document.querySelectorAll('input, textarea');
        for (var i = 0; i < els.length; i++) {
          var el = els[i];
          if (!el.id) el.id = 'st-input-' + i;
          if (!el.name) el.name = el.id;
          if (!el.getAttribute('autocomplete')) el.setAttribute('autocomplete', 'off');
          if (!el.getAttribute('aria-label')) el.setAttribute('aria-label', el.placeholder || 'Campo de entrada');
        }
      }
      fix();
      var mo = new MutationObserver(fix);
      mo.observe(P.document.body, { childList: true, subtree: true });
    })();
    </script>
    """,
    height=0,
)