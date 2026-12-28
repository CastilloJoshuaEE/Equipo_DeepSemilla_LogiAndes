"""Vecino más cercano, 2-opt, orden exacto y reparto por capacidad (CVRP)."""


from itertools import combinations, permutations

from .schedule import zone_for


def nearest_neighbor_order(indices: list, matrix: dict) -> list:
    """Ordena las paradas con el algoritmo del vecino mas cercano.

    Args:
        indices: Lista de indices de paradas a ordenar.
        matrix: Matriz de distancias entre paradas.

    Returns:
        Lista de indices en el orden de visita.
    """
    remaining = set(indices)
    order, current = [], 0
    while remaining:
        nxt = min(remaining, key=lambda j: matrix[current, j])
        order.append(nxt)
        remaining.remove(nxt)
        current = nxt
    return order


def two_opt(order: list, matrix: dict) -> list:
    """Mejora un orden con el algoritmo 2-opt (solo kilometros).

    Args:
        order: Lista de indices en el orden inicial.
        matrix: Matriz de distancias entre paradas.

    Returns:
        Lista de indices en el orden mejorado.
    """
    best = order[:]

    def length(seq):
        chain = [0] + seq + [0]
        return sum(matrix[chain[i], chain[i + 1]] for i in range(len(chain) - 1))

    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 1, len(best)):
                candidate = best[:i] + list(reversed(best[i:j + 1])) + best[j + 1:]
                if length(candidate) + 1e-9 < length(best):
                    best, improved = candidate, True
    return best


def exact_order(indices: list, matrix: dict):
    """Calcula el orden optimo exacto de un viaje por permutaciones.

    Args:
        indices: Lista de indices de paradas.
        matrix: Matriz de distancias.

    Returns:
        Una tupla `(best_order, best_cost)` con el mejor orden y su
        distancia total en kilometros.
    """
    best_order, best_cost = None, float("inf")
    for candidate in permutations(indices):
        chain = (0,) + candidate + (0,)
        cost = sum(matrix[chain[i], chain[i + 1]] for i in range(len(chain) - 1))
        if cost < best_cost:
            best_order, best_cost = list(candidate), cost
    return best_order, best_cost


def assign_trips(stops: list, capacity: int) -> list:
    """Reparte las paradas en viajes respetando la capacidad del camion.

    Prioriza urgentes, luego Zona A, luego mayor cantidad de cajas.

    Args:
        stops: Lista de paradas con `mercado`, `cajas` y `urgente`.
        capacity: Capacidad del camion en cajas.

    Returns:
        Lista de viajes, cada uno una lista de paradas.

    Raises:
        ValueError: Si un pedido supera la capacidad del camion.
    """
    ordered = sorted(stops, key=lambda p: (
        not bool(p.get("urgente", False)),
        zone_for(p["mercado"]) != "A",
        -int(p["cajas"])))
    trips, current, used = [], [], 0
    for p in ordered:
        qty = int(p["cajas"])
        if qty > capacity:
            raise ValueError(
                f"El pedido de {p['mercado']} ({qty} cajas) supera la "
                f"capacidad por viaje ({capacity}). No se divide el pedido."
            )
        if current and used + qty > capacity:
            trips.append(current)
            current, used = [], 0
        current.append(p)
        used += qty
    if current:
        trips.append(current)
    return trips


def set_partitions(items: list, capacity: int, qty: dict):
    """Genera todos los repartos de `items` en viajes que respetan la capacidad.

    Args:
        items: Lista de indices de paradas.
        capacity: Capacidad del camion.
        qty: Diccionario indice -> cajas.

    Yields:
        Listas de bloques (un bloque por viaje) que respetan la capacidad.
    """
    if not items:
        yield []
        return
    first, rest = items[0], items[1:]
    for r in range(len(rest) + 1):
        for combo in combinations(rest, r):
            block = [first] + list(combo)
            if sum(qty[i] for i in block) > capacity:
                continue
            remaining = [x for x in rest if x not in combo]
            for part in set_partitions(remaining, capacity, qty):
                yield [block] + part
