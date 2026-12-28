"""Normalización de nombres y coincidencia de mercados."""


import re
import unicodedata


# Umbrales de ambiguedad para la busqueda semantica de lugares.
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
