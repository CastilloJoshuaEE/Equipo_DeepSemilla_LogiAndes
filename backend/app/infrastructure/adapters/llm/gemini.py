"""Adaptador de Gemini (texto y visión) mediante LangChain."""
import base64

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.shared.text import content_to_text


class GeminiModel:
    def __init__(self, cfg):
        self.cfg = cfg

    def chat_model(self):
        return ChatGoogleGenerativeAI(model=self.cfg.llm_model, temperature=0,
                                      google_api_key=self.cfg.require_api_key())

    def generate(self, system: str, human: str) -> str:
        response = self.chat_model().invoke(
            [SystemMessage(content=system), HumanMessage(content=human)])
        return content_to_text(response.content)

    def read_image(self, system: str, prompt: str, mime: str, data: bytes):
        encoded = base64.b64encode(data).decode("utf-8")
        message = HumanMessage(content=[
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": f"data:{mime};base64,{encoded}"},
        ])
        return self.chat_model().invoke([SystemMessage(content=system), message]).content
