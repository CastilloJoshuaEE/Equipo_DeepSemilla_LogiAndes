"""Lectura de notas de pedido mediante Gemini Vision.

Envia la imagen al modelo multimodal de Gemini con un prompt estricto que
pide un JSON con las claves de la nota. Despues valida que las cajas sean
un entero positivo y que el mercado exista en las fichas oficiales.
"""
import ast
import base64
import json
import re
import unicodedata

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage

from .config import API_KEY, LLM_MODEL, IMAGE_FILE
from .utils import content_to_text

def _norm(text):
    """Normaliza a minúsculas sin tildes para comparar nombres de mercados.

    E10: se usa para validar que el mercado extraído por Gemini exista en las
    fichas oficiales. Así 'Inaquito' y 'Iñaquito' se consideran iguales.
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower().strip()

def _extract_result_object(content):
    """Convierte la respuesta de Gemini en un diccionario Python.

    Acepta JSON normal, JSON dentro de bloques Markdown y, como recuperación,
    literales de diccionario Python (comillas simples). Nunca ejecuta código.
    """
    text = content_to_text(content)
    if not text:
        raise ValueError("Gemini no devolvió contenido de texto.")

    # Primero intenta interpretar la respuesta completa y luego el bloque JSON.
    candidates = [text.strip()]
    fenced = re.findall(r"```(?:json|javascript|python)?\s*(.*?)```", text, re.I | re.S)
    candidates.extend(fenced)

    # Extrae objetos balanceando llaves para no cortar por llaves dentro de texto.
    start = text.find("{")
    if start >= 0:
        depth = 0
        in_string = False
        quote = None
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    in_string = False
            elif char in ('"', "'"):
                in_string = True
                quote = char
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start:index + 1])
                    break

    errors = []
    seen = set()
    for candidate in candidates:
        candidate = candidate.strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        # Gemini debe entregar JSON; literal_eval permite recuperar respuestas
        # tipo {'mercado': 'San Roque'} sin aceptar llamadas ni código ejecutable.
        for parser in (json.loads, ast.literal_eval):
            try:
                value = parser(candidate)
                if isinstance(value, dict):
                    return value
            except (ValueError, SyntaxError, json.JSONDecodeError) as exc:
                errors.append(str(exc))

    preview = text[:500].replace("\n", " ")
    raise ValueError(
        "Gemini Vision no devolvió un objeto JSON/diccionario válido. "
        f"Respuesta recibida: {preview}"
    )


def read_order_image(image_path=IMAGE_FILE):
    if not API_KEY:
        raise RuntimeError("Falta GOOGLE_API_KEY.")

    mime_type = getattr(image_path, "type", None) or "image/png"
    if hasattr(image_path, "getvalue"):
        raw_bytes = image_path.getvalue()
        if not raw_bytes:
            raise ValueError("El archivo de imagen está vacío.")
    else:
        with open(str(image_path), "rb") as image_file:
            raw_bytes = image_file.read()
        if str(image_path).lower().endswith((".jpg", ".jpeg")):
            mime_type = "image/jpeg"

    data = base64.b64encode(raw_bytes).decode("utf-8")
    llm = ChatGoogleGenerativeAI(
        model=LLM_MODEL,
        temperature=0,
        google_api_key=API_KEY,
    )
    prompt = """Analiza visualmente la nota de pedido de LogiAndes.
Extrae exclusivamente información que sea visible en la imagen.
Responde ÚNICAMENTE con un objeto JSON válido, sin Markdown ni explicaciones.
Usa exactamente estas claves: mercado, comerciante, producto, cajas,
urgente, hora_limite, fecha, firma, observaciones, valida, motivo_rechazo.
Reglas:
- Usa null cuando un dato no sea legible o no aparezca.
- urgente debe ser true o false; si no se puede determinar, usa false.
- cajas debe ser un número entero o null.
- valida debe ser false si falta el mercado o la cantidad de cajas; en otro caso true.
- No inventes datos ni completes información por contexto."""

    message = HumanMessage(content=[
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": f"data:{mime_type};base64,{data}"},
    ])
    response = llm.invoke([
        SystemMessage(content="Eres un extractor documental estricto. Devuelve solo JSON válido."),
        message,
    ])

    result = _extract_result_object(response.content)
   # E10: validación reforzada del resultado de visión
    # 1. Normalizar cajas: si Gemini devolvió "80" como string, convertir a int.
    #    Si devolvió "ochenta", rechazar con mensaje claro.
    cajas = result.get("cajas")
    if isinstance(cajas, str):
        try:
            cajas = int(cajas)
            result["cajas"] = cajas
        except ValueError:
            result["valida"] = False
            result["motivo_rechazo"] = (
                f"La cantidad de cajas '{cajas}' no es un número entero."
            )
            return result

    # 2. Si cajas no es None, debe ser un entero estrictamente positivo.
    #    Se excluye bool porque isinstance(True, int) es True en Python.
    if cajas is not None and (
        not isinstance(cajas, int)
        or isinstance(cajas, bool)
        or cajas <= 0
    ):
        result["valida"] = False
        result["motivo_rechazo"] = (
            f"La cantidad de cajas debe ser un entero mayor que 0, recibido {cajas}."
        )
        return result

    # 3. Validar que el mercado extraído exista en las fichas oficiales.
    #    Se importa aquí para evitar dependencia circular (knowledge importa
    #    config y utils, y vision ya importa config y utils).
    if result.get("mercado"):
        try:
            from .knowledge import parse_place_fiches
            nombres_validos = {_norm(p["Nombre"]) for p in parse_place_fiches()}
            if _norm(result["mercado"]) not in nombres_validos:
                result["valida"] = False
                result["motivo_rechazo"] = (
                    f"El mercado '{result['mercado']}' no existe en las fichas oficiales."
                )
                return result
        except Exception as exc:
            # Si parse_place_fiches falla, no bloqueamos la nota: solo
            # registramos la advertencia en observaciones para que el
            # orquestador pida confirmación manual.
            result["observaciones"] = (
                f"No se pudo validar el mercado contra las fichas: {exc}"
            )

    # 4. Validaciones finales: mercado y cajas son obligatorios.
    if not result.get("mercado") or result.get("cajas") is None:
        result["valida"] = False
        result["motivo_rechazo"] = "La nota debe incluir mercado y número de cajas."
    else:
        result.setdefault("valida", True)
        result.setdefault("motivo_rechazo", None)

    return result
