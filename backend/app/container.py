"""Raíz de composición. Las dependencias pesadas se cargan al primer uso."""
import threading
from functools import cached_property

from app.domain.locations.fiches import parse_fiches_text
from app.infrastructure.config.settings import settings


class Container:
    def __init__(self, cfg=settings):
        self.cfg = cfg
        self._agent = None
        self._agent_lock = threading.Lock()

    def observability_url(self):
        from app.infrastructure.adapters.llm.observability import inicializar_phoenix
        return inicializar_phoenix()

    def observability_status(self) -> dict:
        from app.infrastructure.adapters.llm import observability
        url = observability.inicializar_phoenix()
        return {"phoenix_url": url, "motivo": observability.motivo_no_disponible()}

    def load_places(self) -> list:
        return parse_fiches_text(self.cfg.places_file.read_text(encoding="utf-8"))

    @cached_property
    def network(self):
        from app.infrastructure.adapters.geospatial.road_network import RoadNetwork
        return RoadNetwork(self.cfg.graph_file, self.cfg.graph_cache_file)

    @cached_property
    def planning(self):
        from app.application.use_cases.planning_service import PlanningService
        from app.infrastructure.adapters.geospatial.folium_maps import FoliumMapRenderer
        return PlanningService(self.network, FoliumMapRenderer(self.network, self.cfg.output_dir))

    @cached_property
    def vector_store(self):
        from app.infrastructure.adapters.vector_store.chroma_store import ChromaStore
        return ChromaStore(self.cfg, self.load_places)

    @cached_property
    def model(self):
        from app.infrastructure.adapters.llm.gemini import GeminiModel
        return GeminiModel(self.cfg)

    @cached_property
    def normative(self):
        from app.application.use_cases.normative import NormativeQueries
        return NormativeQueries(self.vector_store, self.model)

    @cached_property
    def places(self):
        from app.application.use_cases.places import PlaceSearch
        return PlaceSearch(self.vector_store, self.load_places)

    @cached_property
    def vision(self):
        from app.application.use_cases.vision import NoteReading
        return NoteReading(self.model, self.load_places, self.cfg.image_file)

    @cached_property
    def audit(self):
        from app.application.use_cases.audit import DispatchRegistry
        from app.infrastructure.adapters.persistence.audit_log import (JsonlAuditLog,
                                                                       PostgresAuditLog)
        log = (PostgresAuditLog(self.cfg.database_url) if self.cfg.database_url
               else JsonlAuditLog(self.cfg.registry_dir))
        return DispatchRegistry(log)

    def agent(self):
        with self._agent_lock:
            if self._agent is None:
                from app.infrastructure.adapters.llm.agent import LogiAndesAgent
                from app.infrastructure.adapters.llm.tools import build_tools
                from app.infrastructure.adapters.persistence.checkpoint import create_checkpointer
                self.observability_url()  # instrumenta LangChain si Phoenix está activo
                model = self.model.chat_model()
                self._agent = LogiAndesAgent(model, build_tools(self),
                                             create_checkpointer(self.cfg.database_url))
        return self._agent

    @cached_property
    def conversation(self):
        from app.application.use_cases.chat import Conversation
        return Conversation(self.agent)

    def evaluate_conversations(self) -> list:
        from app.infrastructure.adapters.llm.judge import (CONVERSACIONES_DE_PRUEBA,
                                                           evaluar_conversaciones)
        self.cfg.require_api_key()
        return evaluar_conversaciones(CONVERSACIONES_DE_PRUEBA)
