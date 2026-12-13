"""Orquestador del asistente LogiAndes con LangChain y Gemini.

Este modulo define las herramientas del agente (normativa, lugares, rutas,
multimodal y registro) y construye el orquestador con `create_agent` y
memoria multi-turno. El orquestador decide que herramienta usar en cada
consulta y conserva el contexto de la conversacion con `InMemorySaver`.
"""

import json
import unicodedata
import re

from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

from .config import API_KEY, LLM_MODEL, VEHICLES, IMAGE_FILE
from .knowledge import answer_policy, retrieve_places, parse_place_fiches
from .routing import calcular_ruta_despacho
from .actions import calcular_rutas_multiples, registrar_despacho
from .vision import read_order_image

# Umbrales de ambiguedad para la busqueda semantica de lugares.
# Se ajustan con los experimentos de la seccion 7 del informe.
AMBIGUITY_GAP = 0.08      # diferencia minima entre los dos primeros resultados
MAX_DISTANCE = 1.0        # distancia vectorial maxima aceptable


def _norm(text: str) -> str:
    """Normaliza un texto para comparar nombres de mercados.

    Pasa a minusculas, elimina tildes (Inaquito == Inaquito), reemplaza
    caracteres no alfanumericos por espacios y quita el prefijo
    'mercado (de|del)'.

    Args:
        text: Texto a normalizar.

    Returns:
        El texto normalizado, sin tildes y en minusculas.

    Example:
        >>> _norm("Mercado San Roque")
        'san roque'
        >>> _norm("Inaquito")
        'inaquito'
    """
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9n ]+", " ", text)
    text = re.sub(r"^\s*mercado\s+(de\s+|del\s+)?", "", text.strip())
    return re.sub(r"\s+", " ", text).strip()


def _place_json(p: dict) -> dict:
    """Convierte una ficha de lugar en un JSON minimo para el LLM.

    Args:
        p: Diccionario con las claves de una ficha (Nombre, ID,
            LATITUD, LONGITUD).

    Returns:
        Diccionario con las claves `nombre`, `id`, `lat` y `lon`.
    """
    return {"nombre": p["Nombre"], "id": p["ID"],
            "lat": float(p["LATITUD"]), "lon": float(p["LONGITUD"])}


@tool
def consultar_normativa(pregunta: str) -> str:
    """Consulta las reglas internas de LogiAndes.

    Toda respuesta sobre horarios, zonas, pico y placa, multas, costos y
    procedimientos debe usar esta herramienta. Internamente llama a
    `answer_policy` con top_k=4.

    Args:
        pregunta: Pregunta en lenguaje natural sobre la normativa.

    Returns:
        Respuesta del LLM basada exclusivamente en los chunks recuperados
        de la base de conocimiento, citando archivo y seccion.
    """
    return answer_policy(pregunta, top_k=4)


@tool
def leer_nota_pedido_de_prueba() -> str:
    """Analiza la imagen original nota_pedido_san_roque.png con Gemini Vision.

    Se usa para demostrar el agente multimodal sin necesidad de subir una
    imagen desde el chat.

    Returns:
        Un string JSON con los campos extraidos de la nota (mercado,
        cajas, urgente, hora_limite, fecha, valida, motivo_rechazo), o un
        mensaje de error si la lectura falla.
    """
    try:
        return json.dumps(read_order_image(IMAGE_FILE), ensure_ascii=False)
    except Exception as exc:
        return f"No se pudo leer la nota: {exc}"


@tool
def buscar_mercados(consulta: str) -> str:
    """Busca mercados por nombre o similitud semantica.

    Estrategia de resolucion en tres pasos:
    1. Coincidencia por nombre completo (la consulta contiene el nombre
       oficial, sin tildes ni mayusculas).
    2. Prefijo incompleto (la consulta termina en "san" o "santa").
    3. Busqueda semantica con umbral de distancia.

    Args:
        consulta: Texto del usuario que menciona un mercado.

    Returns:
        Un string JSON con los mercados encontrados (nombre, id, lat,
        lon, zona, distancia_vectorial y ficha). Si hay ambiguedad,
        empieza con 'RESULTADOS AMBIGUOS.' y pide al usuario que elija.
    """
    q = _norm(consulta)
    places = parse_place_fiches()

    # 1) Coincidencia por nombre completo.
    matches = [p for p in places
               if re.search(rf"\b{re.escape(_norm(p['Nombre']))}\b", q)]
    if matches:
        best = max(matches, key=lambda p: len(_norm(p["Nombre"])))
        return json.dumps([_place_json(best)], ensure_ascii=False)

    # 2) Prefijo incompleto: la consulta termina en "san" o "santa".
    tokens = q.split()
    if tokens and tokens[-1] in {"san", "santa"}:
        prefix = tokens[-1] + " "
        candidates = [p for p in places if _norm(p["Nombre"]).startswith(prefix)]
        if candidates:
            return ("RESULTADOS AMBIGUOS. Pregunta al usuario cual desea: "
                    + json.dumps([_place_json(p) for p in candidates],
                                 ensure_ascii=False))

    # 3) Busqueda semantica con umbral.
    results = [(d, s) for d, s in retrieve_places(consulta, top_k=5)
               if float(s) <= MAX_DISTANCE]
    if not results:
        return "No se encontraron mercados."
    output = [{"nombre": d.metadata.get("name"),
               "id": d.metadata.get("place_id"),
               "lat": d.metadata.get("lat"),
               "lon": d.metadata.get("lon"),
               "zona": d.metadata.get("zona"),
               "distancia_vectorial": round(float(s), 4),
               "ficha": d.page_content} for d, s in results]
    if (len(output) > 1 and
            abs(output[0]["distancia_vectorial"]
                - output[1]["distancia_vectorial"]) < AMBIGUITY_GAP):
        return ("RESULTADOS AMBIGUOS. Pregunta al usuario cual desea. Opciones: "
                + json.dumps(output[:3], ensure_ascii=False))
    return json.dumps(output[:3], ensure_ascii=False)


def create_logiandes_agent():
    """Construye el orquestador con memoria multi-turno y las cinco herramientas.

    Returns:
        Un agente de LangChain con `InMemorySaver` como checkpointer, listo
        para invocar con `agente.invoke({"messages": [...]}, config)`.

    Raises:
        RuntimeError: Si falta `GOOGLE_API_KEY` en el archivo `.env`.

    Note:
        El agente usa `gemini-3.1-flash-lite` con temperatura 0 para que
        las respuestas sean deterministas y el ruteo entre herramientas
        sea estable.
    """
    if not API_KEY:
        raise RuntimeError("Configura GOOGLE_API_KEY en .env")
    llm = ChatGoogleGenerativeAI(model=LLM_MODEL, temperature=0,
                                 google_api_key=API_KEY)
    system = """Eres el asistente de logistica de LogiAndes S.A.
Coordina las herramientas de normativa, mercados, rutas y registro.
REGLAS:
- Nunca inventes distancias, coordenadas, costos, multas, horarios o reglas.
- Para normativa usa consultar_normativa y cita documento/seccion.
- Para notas de pedido usa leer_nota_pedido_de_prueba cuando el usuario indique
  que adjunta la imagen de prueba; verifica el resultado con el usuario.
- Para cada mercado usa buscar_mercados; si hay ambiguedad, pregunta antes
  de calcular.
- Para UN SOLO camion usa calcular_ruta_despacho.
- Para DOS O MAS camiones en la misma peticion usa calcular_rutas_multiples.
  Esta tool genera UN SOLO mapa con todas las rutas en colores distintos.
  No llames a calcular_ruta_despacho varias veces para varios camiones.
- REGLA CRITICA: si el usuario pide planificar con dos o mas camiones en la
  misma peticion, NUNCA llames a calcular_ruta_despacho. NUNCA generes un
  mapa por cada camion. SIEMPRE usa calcular_rutas_multiples, que genera
  un solo mapa con todas las rutas juntas. Si por error llamaste a
  calcular_ruta_despacho varias veces, detente, descarta esos resultados
  y vuelve a llamar a calcular_rutas_multiples.
- Si el usuario pide un mapa por separado para cada camion, usa
  calcular_ruta_despacho una vez por camion y avisa que se generan mapas
  individuales. Si no lo pide explicitamente, asume que quiere un solo mapa
  con todas las rutas.
- Pide los datos faltantes en varios turnos y conserva el contexto.
- Verifica capacidad, horarios, restricciones y advertencias que devuelve
  la tool.
- Antes de registrar pide confirmacion explicita y nombre del conductor.
- Registra solo con todos los campos obligatorios mediante registrar_despacho.
- Si no hay evidencia documental responde: No tengo esa informacion.
- No confundas reglas ficticias locales con normativa municipal real.
FORMATO PARA EXTRAER PARADAS (JSON):
{"mercado":"nombre oficial","cajas":80,"urgente":true,"lat":-0.219085,"lon":-78.521437}
Ejemplo: "San Roque, 80 cajas urgentes" -> objeto de parada con coordenadas unicamente despues de consultar buscar_mercados.
Habla en espanol claro y profesional."""
    return create_agent(
        model=llm,
        tools=[consultar_normativa, buscar_mercados,
               calcular_ruta_despacho,calcular_rutas_multiples, registrar_despacho,
               leer_nota_pedido_de_prueba],
        system_prompt=system,
        checkpointer=InMemorySaver(),
    )