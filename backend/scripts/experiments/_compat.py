"""Nombres del proyecto original para los experimentos, sobre la nueva arquitectura."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.container import Container  # noqa: E402
from app.domain.locations.matching import _norm  # noqa: E402,F401
from app.domain.routes.heuristics import (assign_trips, exact_order,  # noqa: E402,F401
                                          nearest_neighbor_order, two_opt)
from app.domain.routes.optimizer import optimize_plan, trip_cost  # noqa: E402,F401
from app.domain.routes.rules import VEHICLES  # noqa: E402,F401
from app.infrastructure.config.settings import settings  # noqa: E402

_c = Container()
API_KEY, LLM_MODEL = settings.google_api_key, settings.llm_model
PLACES_FILE, GRAPH_FILE = settings.places_file, settings.graph_file
KNOWLEDGE_DIR = settings.knowledge_dir
parse_place_fiches = _c.load_places


def retrieve_policy(question, top_k=4):
    return _c.vector_store.search_policy(question, top_k)


def retrieve_places(question, top_k=5):
    return _c.vector_store.search_places(question, top_k)


class _BuscarMercados:
    def invoke(self, args):
        return _c.places.search(args["consulta"])


buscar_mercados = _BuscarMercados()


def load_graph():
    return _c.network.load()


def distance_matrix(_graph, stops):
    return _c.network.distance_matrix(stops)
