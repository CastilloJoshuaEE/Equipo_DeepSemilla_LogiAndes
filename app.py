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

st.set_page_config(page_title="DeepSemilla | LogiAndes", layout="wide")
st.title("DeepSemilla – LogiAndes")
st.caption("Asistente conversacional para planificación y optimización de despachos en Quito")
if "tour_nonce" not in st.session_state:
    st.session_state.tour_nonce = 0

st.info("Proyecto académico. Las políticas de circulación y costos son datos ficticios proporcionados para el ejercicio.")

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
    with st.expander("▶ Escenario de demostración"):
        st.caption("Copia este mensaje y pégalo en la pestaña Asistente:")
        st.code(
            "Planifica 350 cajas para San Roque, Central, Santa Clara e Iñaquito "
            "con el camión LA-02 (máx. 200 cajas por viaje). Prioriza las 80 cajas "
            "urgentes de San Roque antes de las 08:00. Fecha de despacho: 15/12/2026. "
            "Propón la hora de salida. No registres todavía el despacho.",
            language=None,
        )
    st.divider()
    st.write("Flota")
    for name, v in VEHICLES.items():
        st.write(f"{name}: {v['capacidad']} cajas – placa {v['placa']}")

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
                mapa_path_en_respuesta = None
                try:
                    data = json.loads(answer)
                    if isinstance(data, dict) and "mapa_html" in data:
                        mapa_path_en_respuesta = data["mapa_html"]
                except (json.JSONDecodeError, TypeError):
                    match = re.search(r'"mapa_html"\s*:\s*"([^"]+)"', answer)
                    if match:
                        mapa_path_en_respuesta = match.group(1)

                st.markdown(answer)

                if mapa_path_en_respuesta:
                    try:
                        mapa_path = Path(mapa_path_en_respuesta)
                        if mapa_path.exists():
                            st.markdown("**Mapa del despacho:**")
                            components.html(
                                mapa_path.read_text(encoding="utf-8"),
                                height=500,
                                scrolling=True,
                            )
                            st.session_state.last_map_path = str(mapa_path)
                        else:
                            st.warning(f"El mapa existe en la respuesta pero no en disco: {mapa_path}")
                    except Exception as exc:
                        st.warning(f"No se pudo renderizar el mapa: {exc}")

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
    st.caption("El mapa utiliza la red vial del archivo GraphML local; no depende de los servidores de teselas de OpenStreetMap.")
    from src.knowledge import parse_place_fiches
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
            if len(quantities) != len(selected): raise ValueError("Debe indicar una cantidad por mercado.")
            urgents = {x.strip().lower() for x in urgent_names.split(",") if x.strip()}
            stops = []
            for name, qty in zip(selected, quantities):
                p = by_name[name]
                stops.append({"mercado":name,"lat":float(p["LATITUD"]),
                    "lon":float(p["LONGITUD"]),"cajas":qty,
                    "urgente":name.lower() in urgents})
            with st.status("Calculando la planificación…", expanded=True) as est:
                st.write("🛣️ Calculando distancias con Dijkstra sobre el grafo vial…")
                st.write("🔀 Optimizando el orden de visita (vecino más cercano + 2-opt)…")
                st.write("🗺️ Generando el mapa…")
                result = calculate_dispatch(stops, vehicle, f"{date:%Y-%m-%d} {time:%H:%M}")
                est.update(label="Planificación lista", state="complete", expanded=False)
            st.json(result)
            map_path = Path(result["mapa_html"])
            st.components.v1.html(map_path.read_text(encoding="utf-8"), height=650, scrolling=True)
            st.download_button("Descargar mapa HTML", map_path.read_bytes(),
                file_name="mapa_despacho_logiandes.html", mime="text/html")
        except Exception as e:
            st.error(str(e))

with tab_tests:
    st.subheader("Pruebas de control")
    st.markdown("**1. Consulta sin respaldo documental**")
    st.write("Pregunta: ¿Cuál es el precio de la leche?")
    if st.button("Ejecutar prueba RAG"):
        try:
            with st.spinner("Consultando la normativa…"):
                st.markdown(answer_policy("¿Cuál es el precio de la leche?"))
        except Exception as e: st.error(str(e))
    st.markdown("**2. Registro sin conductor**")
    st.write("Datos enviados: fecha, camión, mercados, cajas, km, duración y costo. Falta el conductor.")
    if st.button("Probar registro incompleto"):
        datos_prueba = {
            "fecha": "2026-12-15",
            "camion": "LA-02",
            "conductor": "",  # falta a propósito
            "mercados": ["San Roque"],
            "cajas": {"San Roque": 80},
            "kilometros": 12.5,
            "duracion": "01:30",
            "costo": 35.0,
        }
        # Mostrar los datos parciales que SÍ llegaron
        st.markdown("**Datos recibidos (sin conductor):**")
        st.json({k: v for k, v in datos_prueba.items() if k != "conductor"})

        # Ejecutar el validador y mostrar el resultado
        result = register_dispatch(datos_prueba)
        st.markdown("**Resultado del validador:**")
        st.json(result)
    st.markdown("**3. Consulta normativa**")
    q = st.text_input("Consulta sobre reglas internas", "¿Cuánto cuesta la multa por detenerse en doble fila en la Amazonas?")
    if st.button("Consultar normativa"):
        try:
            with st.spinner("Consultando la normativa…"):
                st.markdown(answer_policy(q))
        except Exception as e: st.error(str(e))

# Visita guiada (debe ir al final del script)
render_tour(st.session_state.tour_nonce)