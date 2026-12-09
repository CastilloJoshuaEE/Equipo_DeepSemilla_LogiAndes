import json
import unicodedata
import re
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

# Ajustar con los experimentos de la sección 7, no son valores validados.
AMBIGUITY_GAP = 0.08      # diferencia mínima entre los dos primeros resultados
MAX_DISTANCE = 1.0        # distancia vectorial máxima aceptable

def _norm(text: str) -> str:
    """Minúsculas, sin tildes (Inaquito == Iñaquito) y sin prefijo 'mercado (de|del)'."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9ñ ]+", " ", text)
    text = re.sub(r"^\s*mercado\s+(de\s+|del\s+)?", "", text.strip())
    return re.sub(r"\s+", " ", text).strip()

def _place_json(p):
    return {"nombre": p["Nombre"], "id": p["ID"],
            "lat": float(p["LATITUD"]), "lon": float(p["LONGITUD"])}
    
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
    """Busca mercados por nombre o similitud semántica. Devuelve nombres,
    coordenadas y metadata para que el usuario confirme lugares ambiguos."""
    q = _norm(consulta)
    places = parse_place_fiches()

    # 1) Coincidencia por nombre completo (la consulta contiene el nombre oficial).
    #    Se elige el nombre más largo para que "san antonio de pichincha"
    #    no se confunda con otro más corto.
    matches = [p for p in places
               if re.search(rf"\b{re.escape(_norm(p['Nombre']))}\b", q)]
    if matches:
        best = max(matches, key=lambda p: len(_norm(p["Nombre"])))
        return json.dumps([_place_json(best)], ensure_ascii=False)

    # 2) Prefijo incompleto: la consulta termina en "san"/"santa" sin más texto.
    tokens = q.split()
    if tokens and tokens[-1] in {"san", "santa"}:
        prefix = tokens[-1] + " "
        candidates = [p for p in places if _norm(p["Nombre"]).startswith(prefix)]
        if candidates:
            return ("RESULTADOS AMBIGUOS. Pregunta al usuario cuál desea: "
                    + json.dumps([_place_json(p) for p in candidates],
                                 ensure_ascii=False))

    # 3) Búsqueda semántica con umbral.
    results = [(d, s) for d, s in retrieve_places(consulta, top_k=5)
               if float(s) <= MAX_DISTANCE]
    if not results:
        return "No se encontraron mercados."
    output = [{"nombre": d.metadata.get("name"), "id": d.metadata.get("place_id"),
               "lat": d.metadata.get("lat"), "lon": d.metadata.get("lon"),
               "zona": d.metadata.get("zona"),
               "distancia_vectorial": round(float(s), 4),
               "ficha": d.page_content} for d, s in results]
    if (len(output) > 1 and
            abs(output[0]["distancia_vectorial"] - output[1]["distancia_vectorial"]) < AMBIGUITY_GAP):
        return ("RESULTADOS AMBIGUOS. Pregunta al usuario cuál desea. Opciones: "
                + json.dumps(output[:3], ensure_ascii=False))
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
