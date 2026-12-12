"""Funciones auxiliares para normalizar respuestas de modelos LangChain."""

def content_to_text(content) -> str:
    """Convierte contenido de Gemini/LangChain a texto legible.

    Gemini puede devolver una cadena o una lista de bloques como
    {"type": "text", "text": "...", "extras": {...}}.
    Se omiten metadatos, firmas y bloques que no sean texto.

    Cambios de robustez:
    - Si content es None, devuelve "".
    - Si content es una lista vacía o con bloques sin 'text', devuelve "".
    - Si content es un dict sin 'text', devuelve "".
    - Nunca lanza excepción; siempre devuelve un string.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                if block.strip():
                    parts.append(block.strip())
            elif isinstance(block, dict):
                text = block.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
        return "\n\n".join(parts).strip()
    if isinstance(content, dict):
        text = content.get("text")
        if isinstance(text, str):
            return text.strip()
        # Si el dict no tiene 'text', intentar con 'content' o 'message'
        for key in ("content", "message", "output"):
            val = content.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        return ""
    return str(content).strip()
