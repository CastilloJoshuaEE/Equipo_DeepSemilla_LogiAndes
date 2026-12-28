"""Fachada de planificación: inyecta puertos y limita el cálculo simultáneo."""
import threading

from . import planning


class PlanningService:
    def __init__(self, network, maps):
        self.network, self.maps = network, maps
        # Un cálculo a la vez: evita picos de memoria en instancias de 512 MB.
        self._lock = threading.Lock()

    def single(self, stops: list, vehicle: str, departure: str) -> dict:
        with self._lock:
            self.maps.prune()
            return planning.calculate_dispatch(self.network, self.maps, stops, vehicle, departure)

    def multiple(self, trucks: list, departure: str) -> dict:
        with self._lock:
            self.maps.prune()
            return planning.calculate_multiple_dispatches(self.network, self.maps, trucks, departure)
