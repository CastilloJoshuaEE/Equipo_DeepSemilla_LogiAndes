"""Funciones auxiliares para normalizar respuestas de modelos LangChain."""


def content_to_text(content) -> str:
    """Convierte contenido de Gemini/LangChain a texto legible.

    Gemini puede devolver una cadena o una lista de bloques como
    `{"type": "text", "text": "...", "extras": {...}}`. Se omiten los
    metadatos, las firmas y los bloques que no sean texto.

    Args:
        content: Contenido devuelto por `llm.invoke(...).content`. Puede
            ser `None`, un string, una lista de bloques o un diccionario.

    Returns:
        El texto plano, sin metadatos ni firmas. Nunca lanza excepcion;
        si no puede extraer texto, devuelve una cadena vacia.

    Example:
        >>> content_to_text([{"type": "text", "text": "Hola"}])
        'Hola'
        >>> content_to_text(None)
        ''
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
        for key in ("content", "message", "output"):
            val = content.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        return ""
    return str(content).strip()
