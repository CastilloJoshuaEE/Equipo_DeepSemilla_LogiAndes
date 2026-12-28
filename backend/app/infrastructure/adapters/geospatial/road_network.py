"""Adaptador del grafo vial (GraphML -> NetworkX, Dijkstra).

El GraphML original (24 MB) solo se lee. Para caber en 512 MB, en el build se
genera una versión compacta (mismos nodos; por cada par, la arista más corta,
que es la única que usa Dijkstra). OSMnx se importa solo al generar esa caché.
"""


import hashlib
import logging
import os
import pickle
import threading
from pathlib import Path

import networkx as nx
import numpy as np

from app.domain.routes.rules import PLANT

log = logging.getLogger("logiandes.grafo")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def compact_from_graphml(path: Path) -> nx.DiGraph:
    """Lee el GraphML con OSMnx y conserva solo lo que usa la aplicación."""
    import osmnx as ox

    full = ox.load_graphml(path)
    G = nx.DiGraph()
    for node, data in full.nodes(data=True):
        G.add_node(node, x=float(data["x"]), y=float(data["y"]))
    for u, v, data in full.edges(data=True):
        length = float(data["length"])
        if G.has_edge(u, v) and G[u][v]["length"] <= length:
            continue
        attrs = {"length": length}
        if data.get("geometry") is not None:
            attrs["geometry"] = tuple(
                (float(x), float(y)) for x, y in data["geometry"].coords)
        G.add_edge(u, v, **attrs)
    return G


class RoadNetwork:
    """Implementa el puerto `RoadNetworkPort` sobre NetworkX."""

    def __init__(self, graph_file: Path, cache_file: Path):
        self.graph_file, self.cache_file = graph_file, cache_file
        self._graph = None
        self._lock = threading.Lock()

    def load(self) -> nx.DiGraph:
        with self._lock:
            if self._graph is None:
                if not self.graph_file.is_file():
                    raise FileNotFoundError(f"No existe el grafo vial: {self.graph_file}")
                digest = _sha256(self.graph_file)
                graph = self._read_cache(digest) or self._build_cache(digest)
                self._ids = list(graph.nodes)
                self._lat = np.radians([graph.nodes[n]["y"] for n in self._ids])
                self._lon = np.radians([graph.nodes[n]["x"] for n in self._ids])
                self._graph = graph
        return self._graph

    def _read_cache(self, digest: str):
        # pickle solo de un archivo generado por esta aplicación en su build.
        try:
            with self.cache_file.open("rb") as f:
                stored, graph = pickle.load(f)
            return graph if stored == digest else None
        except FileNotFoundError:
            return None
        except Exception as exc:
            log.warning("Caché del grafo ilegible, se regenera: %s", exc)
            return None

    def _build_cache(self, digest: str) -> nx.DiGraph:
        graph = compact_from_graphml(self.graph_file)
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_file.with_suffix(".tmp")
            with tmp.open("wb") as f:
                pickle.dump((digest, graph), f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, self.cache_file)
        except OSError as exc:
            log.warning("No se pudo guardar la caché del grafo: %s", exc)
        return graph

    def nearest_node(self, lat: float, lon: float):
        """Nodo más cercano por distancia haversine."""
        self.load()
        lat, lon = np.radians(float(lat)), np.radians(float(lon))
        a = (np.sin((self._lat - lat) / 2) ** 2
             + np.cos(lat) * np.cos(self._lat) * np.sin((self._lon - lon) / 2) ** 2)
        return self._ids[int(np.argmin(a))]

    def distance_matrix(self, stops: list):
        """Calcula la matriz de distancias con Dijkstra sobre el grafo.

        Args:
            G: Grafo de NetworkX.
            stops: Lista de paradas con `lat`, `lon` y `mercado`.

        Returns:
            Una tupla `(matrix, paths, all_stops)` donde `matrix[i, j]` es la
            distancia en kilometros entre el nodo i y el j, `paths[i, j]` es
            el camino de nodos y `all_stops` incluye la planta al inicio.

        Raises:
            ValueError: Si no hay conexion vial entre dos paradas.
        """
        G = self.load()
        all_stops = [PLANT] + stops
        nodes = [self.nearest_node(p["lat"], p["lon"]) for p in all_stops]
        matrix, paths = {}, {}
        for i, source in enumerate(nodes):
            lengths, node_paths = nx.single_source_dijkstra(
                G, source, weight="length")
            for j, target in enumerate(nodes):
                if target not in lengths:
                    raise ValueError(
                        f"No existe conexion vial entre "
                        f"{all_stops[i]['mercado']} y {all_stops[j]['mercado']}."
                    )
                matrix[i, j] = lengths[target] / 1000.0
                paths[i, j] = node_paths[target]
        return matrix, paths, all_stops
