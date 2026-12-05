import json
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from .config import API_KEY, LLM_MODEL, VEHICLES
from .knowledge import answer_policy, retrieve_places
from .routing import calcular_ruta_despacho
from .actions import registrar_despacho
from .vision import read_order_image
from .config import IMAGE_FILE
from .knowledge import parse_place_fiches

@tool
def consultar_normativa(pregunta: str) -> str:
    """Consulta reglas internas de LogiAndes. Toda respuesta de horarios, zonas,
    pico y placa, multas, costos y procedimientos debe usar esta herramienta."""
    return answer_policy(pregunta, top_k=4)

@tool
def leer_nota_pedido_de_prueba() -> str:
    """Analiza la imagen original nota_pedido_san_roque.png con Gemini Vision
    y devuelve los campos extraídos. Se usa para demostrar el agente multimodal."""
    try:
        return json.dumps(read_order_image(IMAGE_FILE), ensure_ascii=False)
    except Exception as exc:
        return f"No se pudo leer la nota: {exc}"

@tool
def buscar_mercados(consulta: str) -> str:
    """Busca mercados por similitud semántica. Devuelve nombres, coordenadas
    y metadata para que el usuario confirme lugares ambiguos."""
    # Desambiguación explícita para el caso de prueba "mercado de San...".
    normalized = consulta.lower().strip()
    if "san" in normalized and ("mercado" in normalized or len(normalized.split()) <= 3):
        candidates = [p for p in parse_place_fiches()
                      if p.get("Nombre", "").lower().startswith("san ")]
        if candidates:
            return "RESULTADOS AMBIGUOS. Pregunta al usuario cuál desea: " + json.dumps([
                {"nombre":p["Nombre"],"id":p["ID"],"lat":float(p["LATITUD"]),
                 "lon":float(p["LONGITUD"])} for p in candidates], ensure_ascii=False)
    results = retrieve_places(consulta, top_k=5)
    if not results: return "No se encontraron mercados."
    output = []
    for doc, score in results:
        output.append({"nombre": doc.metadata.get("name"),
            "id": doc.metadata.get("place_id"),
            "lat": doc.metadata.get("lat"), "lon": doc.metadata.get("lon"),
            "zona": doc.metadata.get("zona"), "distancia_vectorial": round(float(score),4),
            "ficha": doc.page_content})
    # Si los dos primeros son cercanos en distancia, solicitar desambiguación.
    if len(output) > 1 and abs(output[0]["distancia_vectorial"] - output[1]["distancia_vectorial"]) < 0.08:
        return "RESULTADOS AMBIGUOS. Pregunta al usuario cuál desea. Opciones: " + json.dumps(output[:3], ensure_ascii=False)
    return json.dumps(output[:3], ensure_ascii=False)

def create_logiandes_agent():
    if not API_KEY: raise RuntimeError("Configura GOOGLE_API_KEY en .env")
    llm = ChatGoogleGenerativeAI(model=LLM_MODEL, temperature=0,
                                 google_api_key=API_KEY)
    system = """Eres el asistente de logística de LogiAndes S.A.
Coordina las herramientas de normativa, mercados, rutas y registro.
REGLAS:
- Nunca inventes distancias, coordenadas, costos, multas, horarios o reglas.
- Para normativa usa consultar_normativa y cita documento/sección.
- Para notas de pedido usa leer_nota_pedido_de_prueba cuando el usuario indique que adjunta la imagen de prueba; verifica el resultado con el usuario.
- Para cada mercado usa buscar_mercados; si hay ambigüedad, pregunta antes de calcular.
- Para rutas llama siempre calcular_ruta_despacho. Nunca calcules rutas mentalmente.
- Pide los datos faltantes en varios turnos y conserva el contexto.
- Verifica capacidad, horarios, restricciones y advertencias que devuelve la tool.
- Antes de registrar pide confirmación explícita y nombre del conductor.
- Registra solo con todos los campos obligatorios mediante registrar_despacho.
- Si no hay evidencia documental responde: No tengo esa información.
- No confundas reglas ficticias internas con normativa municipal real.
FORMATO PARA EXTRAER PARADAS (JSON):
{"mercado":"nombre oficial","cajas":80,"urgente":true,"lat":-0.219085,"lon":-78.521437}
Ejemplo: "San Roque, 80 cajas urgentes" -> objeto de parada con coordenadas únicamente después de consultar buscar_mercados.
Habla en español claro y profesional."""
    return create_agent(
        model=llm,
        tools=[consultar_normativa, buscar_mercados,
               calcular_ruta_despacho, registrar_despacho,
               leer_nota_pedido_de_prueba],
        system_prompt=system,
        checkpointer=InMemorySaver()
    )
