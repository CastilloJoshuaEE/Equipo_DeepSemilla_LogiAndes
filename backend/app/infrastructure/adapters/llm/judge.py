"""Evaluacion LLM-as-Judge de las conversaciones del asistente LogiAndes.

Define una rubrica multidimensional (completitud, factualidad, tono y
longitud), un juez LLM con salida estructurada Pydantic y una funcion que
evalua una lista de conversaciones y devuelve un DataFrame con los puntajes.

Uso en app.py:

    from src.judge import evaluar_conversaciones, CONVERSACIONES_DE_PRUEBA
    df = evaluar_conversaciones(CONVERSACIONES_DE_PRUEBA)
"""

import json
import re

from pydantic import BaseModel, Field
from langchain_google_genai import ChatGoogleGenerativeAI

from app.infrastructure.config.settings import settings
from app.shared.text import content_to_text


class Evaluacion(BaseModel):
    """Evaluacion estructurada de una respuesta del agente."""
    completitud: int = Field(ge=1, le=5, description="Cubre todo lo pedido (1-5)")
    factualidad: int = Field(ge=1, le=5, description="No inventa datos (1-5)")
    tono: int = Field(ge=1, le=5, description="Tono apropiado para una agencia (1-5)")
    longitud: int = Field(ge=1, le=5, description="Largo adecuado, ni corto ni excesivo (1-5)")
    justificacion: str = Field(description="Razonamiento breve en 1-2 oraciones")


RUBRICA = """Eres un evaluador imparcial de un agente conversacional de logistica.

PREGUNTA DEL USUARIO:
{pregunta}

RESPUESTA DEL AGENTE:
{respuesta}

Evalua la RESPUESTA en una escala 1-5 por cada dimension:
- completitud: cubre todo lo que el usuario pidio.
- factualidad: no inventa datos, cita la fuente cuando aplica.
- tono: cordial y profesional.
- longitud: ni corto ni excesivo.

Devuelve EXCLUSIVAMENTE un objeto JSON valido con estas claves:
{{
  "completitud": <entero 1-5>,
  "factualidad": <entero 1-5>,
  "tono": <entero 1-5>,
  "longitud": <entero 1-5>,
  "justificacion": "<razonamiento breve>"
}}"""


def _parsear_json(texto: str):
    """Intenta extraer un objeto JSON de la respuesta del juez."""
    try:
        return json.loads(texto)
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", texto)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            pass
    m = re.search(r"\{[\s\S]*\}", texto)
    if m:
        try:
            return json.loads(m.group())
        except Exception:
            pass
    return None


def evaluar_respuesta(pregunta: str, respuesta: str) -> Evaluacion:
    """Evalua una respuesta con el juez LLM.

    Args:
        pregunta: Pregunta del usuario.
        respuesta: Respuesta del agente.

    Returns:
        Una instancia de Evaluacion con los puntajes y la justificacion.

    Raises:
        ValueError: Si el juez no devuelve un JSON parseable.
    """
    llm = ChatGoogleGenerativeAI(model=settings.llm_model, temperature=0,
                                 google_api_key=settings.require_api_key())
    raw = llm.invoke(RUBRICA.format(pregunta=pregunta, respuesta=respuesta))
    texto = content_to_text(raw.content if hasattr(raw, "content") else raw)
    data = _parsear_json(texto)
    if not data:
        raise ValueError(f"No se pudo parsear la respuesta del juez: {texto[:200]!r}")
    return Evaluacion(**data)


# 10 conversaciones de prueba para evaluar
CONVERSACIONES_DE_PRUEBA = [
    ("Cual es el tope de un almuerzo de trabajo?",
     "El tope de un almuerzo de trabajo es de USD 40 por persona, segun la seccion 4 de la Politica de Despacho."),
    ("Cual es la multa por detenerse en doble fila en la Amazonas?",
     "La multa por detenerse en doble fila en la Zona B es de USD 60, segun la seccion 8 del Reglamento de Circulacion."),
    ("Cual es el precio de la leche?",
     "No tengo esa informacion en la base de conocimiento de LogiAndes."),
    ("Quien conforma el tribunal de tesis?",
     "No tengo esa informacion en la base de conocimiento de LogiAndes, porque el reglamento de LogiAndes no regula tesis."),
    ("Cuantas cajas puede llevar el camion LA-02?",
     "El camion LA-02 tiene una capacidad de 200 cajas, segun la seccion 3 de la Politica de Despacho."),
    ("Que pasa si un camion circula con placa restringida?",
     "Circula con placa restringida en zonas A o B implica una multa de USD 115, segun la seccion 8 del Reglamento."),
    ("Cual es el horario de atencion de la cafeteria?",
     "No tengo esa informacion en la base de conocimiento de LogiAndes."),
    ("Planifica 80 cajas para San Roque en el camion LA-02.",
     "Para calcular la ruta necesito la fecha y la hora de salida. Por ejemplo: 2026-12-15 05:15."),
    ("Registra un despacho de un taxi de Maria Gomez.",
     "Para registrar el despacho necesito el nombre del conductor, la fecha del gasto, el monto, el proveedor, el numero de comprobante y el centro de costo. ¿Me indicas esos datos?"),
    ("Cual es la velocidad de planificacion en la Zona A?",
     "La velocidad de planificacion en la Zona A es de 12 km/h, segun la seccion 6 del Reglamento de Circulacion."),
]


def evaluar_conversaciones(conversaciones: list) -> list:
    """Evalua una lista de conversaciones y devuelve los resultados.

    Args:
        conversaciones: Lista de tuplas (pregunta, respuesta).

    Returns:
        Lista de diccionarios con pregunta, puntajes, promedio y justificacion.
    """
    resultados = []
    for pregunta, respuesta in conversaciones:
        try:
            ev = evaluar_respuesta(pregunta, respuesta)
            resultados.append({
                "pregunta": pregunta[:60] + ("..." if len(pregunta) > 60 else ""),
                "completitud": ev.completitud,
                "factualidad": ev.factualidad,
                "tono": ev.tono,
                "longitud": ev.longitud,
                "promedio": round((ev.completitud + ev.factualidad + ev.tono + ev.longitud) / 4, 2),
                "justificacion": ev.justificacion,
            })
        except Exception as exc:
            resultados.append({
                "pregunta": pregunta[:60] + ("..." if len(pregunta) > 60 else ""),
                "completitud": None,
                "factualidad": None,
                "tono": None,
                "longitud": None,
                "promedio": None,
                "justificacion": f"Error: {exc}",
            })
    return resultados
