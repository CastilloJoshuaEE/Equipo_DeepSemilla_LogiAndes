"""PRUEBAS SIMULADAS: Gemini se sustituye por dobles. LangChain, LangGraph y Chroma son reales."""
import json

from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.application.use_cases.normative import NormativeQueries
from app.application.use_cases.vision import NoteReading
from app.domain.normative.sections import NO_INFO
from app.infrastructure.adapters.vector_store import chroma_store


class FakeChat(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


class NoEmbeddings(DeterministicFakeEmbedding):
    def embed_documents(self, texts):
        raise AssertionError("No debe reindexar: la semilla está al día")


def call(name, args, ident):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": ident}])


def test_agent_tools_memory_and_maps(client, container):
    stops = [{"mercado": "San Roque", "cajas": 80, "urgente": True,
              "lat": -0.219085, "lon": -78.521437}]
    fake = FakeChat(messages=iter([
        call("buscar_mercados", {"consulta": "San Roque"}, "1"),
        call("calcular_ruta_despacho", {"paradas": stops, "camion": "LA-02",
                                        "fecha_hora_salida": "2026-12-15 05:15"}, "2"),
        AIMessage(content="Plan listo"), AIMessage(content="Recuerdo el plan")]))
    container.model.chat_model = lambda: fake
    body = {"message": "Planifica 80 cajas", "thread_id": "hilo-prueba-1"}
    first = client.post("/api/v1/chat", json=body).json()
    assert first["respuesta"] == "Plan listo" and first["mapas"][0]["osm"].endswith(".html")
    second = client.post("/api/v1/chat", json={**body, "has_history": True}).json()
    assert second["mapas"] == [] and second["memoria_reiniciada"] is False
    state = container.agent().graph.get_state({"configurable": {"thread_id": "hilo-prueba-1"}})
    assert sum(m.type == "human" for m in state.values["messages"]) == 2


def test_memory_loss_is_flagged(client, container):
    container.model.chat_model = lambda: FakeChat(messages=iter([AIMessage(content="hola")]))
    reply = client.post("/api/v1/chat", json={"message": "sigue", "thread_id": "hilo-nuevo-9",
                                              "has_history": True}).json()
    assert reply["memoria_reiniciada"] is True


def test_seed_index_is_reused_without_embeddings(monkeypatch, container):
    monkeypatch.setattr(chroma_store, "GoogleGenerativeAIEmbeddings",
                        lambda **kw: NoEmbeddings(size=3072))
    store = container.vector_store
    assert store.build() == {"normativa": 20, "lugares": 51}
    # Consulta real sobre los vectores guardados: un fragmento se encuentra a sí mismo.
    collection = store.stores()[0]._collection
    item = collection.get(limit=1, include=["embeddings", "documents"])
    found = collection.query(query_embeddings=item["embeddings"], n_results=1)
    assert found["documents"][0][0] == item["documents"][0]


class Doc:
    page_content = "regla"
    metadata = {"source": "a.txt", "section": "8"}


def test_rag_filters_by_distance():
    class Store:
        def __init__(self, distance):
            self.distance = distance

        def search_policy(self, question, top_k):
            return [(Doc(), self.distance)]

    class Model:
        def generate(self, system, human):
            assert "[a.txt - seccion 8]" in system
            return "USD 60"

    assert NormativeQueries(Store(0.3), Model()).answer("multa") == "USD 60"
    assert NormativeQueries(Store(0.9), Model()).answer("leche") == NO_INFO


def test_vision_validation(container):
    def reader(payload):
        class Model:
            def read_image(self, *args):
                return "```json\n" + json.dumps(payload) + "\n```"
        return NoteReading(Model(), container.load_places, container.cfg.image_file)

    assert reader({"mercado": "San Roque", "cajas": "80"}).read_sample()["valida"] is True
    assert reader({"mercado": "Inventado", "cajas": 5}).read_sample()["valida"] is False
    assert reader({"mercado": "San Roque", "cajas": -1}).read_sample()["valida"] is False
