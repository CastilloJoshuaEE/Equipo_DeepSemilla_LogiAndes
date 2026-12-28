"""Flujo conversacional: compone el mensaje y delega en el orquestador."""
import json


class Conversation:
    def __init__(self, agent_provider):
        self.agent_provider = agent_provider

    def send(self, message: str, thread_id: str, image_result: dict | None = None,
             has_history: bool = False) -> dict:
        if image_result:
            message += ("\n\n[Imagen procesada por Gemini Vision: "
                        f"{json.dumps(image_result, ensure_ascii=False)}]")
        if not message.strip():
            raise ValueError("El mensaje está vacío.")
        agent = self.agent_provider()
        memory_lost = has_history and not agent.has_memory(thread_id)
        result = agent.invoke(message, thread_id)
        result["memoria_reiniciada"] = memory_lost
        return result
