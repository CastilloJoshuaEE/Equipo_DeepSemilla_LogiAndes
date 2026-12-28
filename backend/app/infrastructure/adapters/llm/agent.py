"""Orquestador LangChain (`create_agent`) con memoria por `thread_id`."""
import json
import re

from langchain.agents import create_agent

from app.shared.text import content_to_text

from .prompts import SYSTEM_PROMPT

_KEYS = {"osm": ("mapa_osm_html", "mapa_html"), "local": ("mapa_local_html", "mapa_html")}


def _maps_from(data) -> dict | None:
    """Nombres de archivo (sin rutas del servidor) de los mapas de un resultado."""
    if not isinstance(data, dict):
        return None
    found = {}
    for kind, keys in _KEYS.items():
        value = next((data[k] for k in keys if data.get(k)), None)
        if value:
            found[kind] = str(value).replace("\\", "/").rsplit("/", 1)[-1]
    return found or None


def extract_maps(messages: list, answer: str) -> list:
    """Mapas generados por las herramientas en el turno actual."""
    maps = []
    for message in reversed(messages):
        if getattr(message, "type", "") == "human":
            break
        if getattr(message, "type", "") == "tool":
            try:
                found = _maps_from(json.loads(content_to_text(message.content)))
            except (json.JSONDecodeError, TypeError):
                continue
            if found:
                maps.insert(0, found)
    if maps:
        return maps
    # Respaldo (comportamiento original): rutas citadas en la respuesta.
    data = dict(re.findall(r'"(mapa_(?:osm_|local_)?html)"\s*:\s*"([^"]+)"', answer))
    found = _maps_from(data)
    return [found] if found else []


class LogiAndesAgent:
    def __init__(self, model, tools: list, checkpointer):
        self.checkpointer = checkpointer
        self.graph = create_agent(model=model, tools=tools, system_prompt=SYSTEM_PROMPT,
                                  checkpointer=checkpointer)

    def has_memory(self, thread_id: str) -> bool:
        return self.checkpointer.get_tuple({"configurable": {"thread_id": thread_id}}) is not None

    def invoke(self, message: str, thread_id: str) -> dict:
        result = self.graph.invoke(
            {"messages": [{"role": "user", "content": message}]},
            config={"configurable": {"thread_id": thread_id}})
        answer = content_to_text(result["messages"][-1].content)
        return {"respuesta": answer, "mapas": extract_maps(result["messages"], answer)}
