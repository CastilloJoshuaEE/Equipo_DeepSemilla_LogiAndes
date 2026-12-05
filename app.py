import streamlit as st
from pathlib import Path
import json, uuid
from src.config import ROOT, IMAGE_FILE, VEHICLES
from src.knowledge import build_vector_stores
from src.vision import read_order_image
from src.agents import create_logiandes_agent
from src.routing import calculate_dispatch
from src.actions import register_dispatch
from src.utils import content_to_text

st.set_page_config(page_title="DeepSemilla | LogiAndes", layout="wide")
st.title("DeepSemilla – LogiAndes")
st.caption("Asistente conversacional para planificación y optimización de despachos en Quito")
st.info("Proyecto académico. Las políticas de circulación y costos son datos ficticios proporcionados para el ejercicio.")

with st.sidebar:
    st.header("Configuración")
    if st.button("Construir / verificar bases vectoriales"):
        with st.spinner("Generando embeddings Gemini y colecciones Chroma..."):
            policy, places = build_vector_stores()
        st.success(f"Normativa: {policy._collection.count()} chunks | Lugares: {places._collection.count()} fichas")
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

tab_chat, tab_image, tab_route, tab_tests = st.tabs([
    "Asistente", "Lectura de nota", "Planificación directa", "Pruebas de control"])

with tab_chat:
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    prompt = st.chat_input("Ej.: Planifica 350 cajas para San Roque, Central, Santa Clara e Iñaquito...")
    if prompt:
        st.session_state.messages.append({"role":"user","content":prompt})
        with st.chat_message("user"): st.markdown(prompt)
        try:
            if st.session_state.agent is None:
                st.session_state.agent = create_logiandes_agent()
            with st.chat_message("assistant"):
                with st.spinner("Consultando agentes especializados..."):
                    result = st.session_state.agent.invoke(
                        {"messages":[{"role":"user","content":prompt}]},
                        config={"configurable":{"thread_id":st.session_state.thread_id}})
                    answer = content_to_text(result["messages"][-1].content)
                st.markdown(answer)
            st.session_state.messages.append({"role":"assistant","content":answer})
        except Exception as e:
            st.error(f"No se pudo procesar la consulta: {e}")

with tab_image:
    st.subheader("Agente multimodal – nota de pedido")
    st.image(str(IMAGE_FILE), caption="Imagen original entregada por el semillero", width=650)
    uploaded = st.file_uploader("Cargar nota de pedido PNG/JPG", type=["png","jpg","jpeg"])
    if st.button("Analizar nota con Gemini Vision"):
        try:
            result = read_order_image(uploaded if uploaded else IMAGE_FILE)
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
            result = calculate_dispatch(stops, vehicle, f"{date:%Y-%m-%d} {time:%H:%M}")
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
        try: st.markdown(__import__("src.knowledge", fromlist=["answer_policy"]).answer_policy("¿Cuál es el precio de la leche?"))
        except Exception as e: st.error(str(e))
    st.markdown("**2. Registro sin conductor**")
    if st.button("Probar registro incompleto"):
        result = register_dispatch({"fecha":"2026-12-15","camion":"LA-02",
            "conductor":"","mercados":["San Roque"],"cajas":{"San Roque":80},
            "kilometros":12.5,"duracion":"01:30","costo":35.0})
        st.json(result)
    st.markdown("**3. Consulta normativa**")
    q = st.text_input("Consulta sobre reglas internas", "¿Cuánto cuesta la multa por detenerse en doble fila en la Amazonas?")
    if st.button("Consultar normativa"):
        try: st.markdown(__import__("src.knowledge", fromlist=["answer_policy"]).answer_policy(q))
        except Exception as e: st.error(str(e))
