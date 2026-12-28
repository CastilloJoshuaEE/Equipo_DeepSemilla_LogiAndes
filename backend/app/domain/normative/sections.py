"""Segmentación de la normativa y reglas de respuesta."""


import re


MAX_DISTANCE = 0.75
NO_INFO = "No tengo esa informacion en la base de conocimiento de LogiAndes."
SYSTEM_PROMPT = (
    "Responde exclusivamente con el contexto. Si no contiene la respuesta, "
    "di literalmente que no tienes esa informacion. No inventes reglas, "
    "multas, horarios ni costos. Cita el archivo y numero de seccion.\n\n"
)


def split_policy_sections(text: str, source: str) -> list:
    """Un fragmento `(texto, metadata)` por sección numerada del documento."""
    matches = list(re.finditer(r"(?m)^(\d+)\.\s+(.+)$", text))
    chunks = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chunks.append((text[match.start():end].strip(), {
            "source": source,
            "section": match.group(1),
            "title": match.group(2).strip(),
        }))
    return chunks
