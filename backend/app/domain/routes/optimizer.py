"""Optimización del plan considerando ventanas horarias."""


from datetime import datetime
from itertools import permutations

from .heuristics import assign_trips, nearest_neighbor_order, set_partitions, two_opt
from .rules import (COST_HOUR, COST_KM, FIXED_COST, MAX_PARTITION_STOPS,
                    MAX_PERMUTATION_STOPS, MAX_SHIFT_HOURS, MAX_TRIP_HOURS,
                    URGENT_DEADLINE_HOUR, VEHICLES)
from .schedule import route_metrics


def trip_cost(metrics: dict) -> float:
    """Calcula el costo de un viaje (km + horas + fijo por viaje).

    Args:
        metrics: Diccionario devuelto por `route_metrics`.

    Returns:
        Costo total en USD.
    """
    return (metrics["km"] * COST_KM
            + metrics["duration_min"] / 60.0 * COST_HOUR + FIXED_COST)


def score_trip(metrics: dict, ctx: dict) -> tuple:
    """Calcula la clave lexicografica para ordenar viajes candidatos.

    La clave ordena por, en este orden: urgentes tardios, exceso de
    cadena de frio, exceso de jornada acumulada, minutos totales y costo.
    Menor es mejor.

    Args:
        metrics: Diccionario devuelto por `route_metrics`.
        ctx: Contexto del plan con `urgent_names`, `deadline` y `plan_start`.

    Returns:
        Tupla `(late, cold_over, shift_over, duration_min, cost)`.
    """
    late = sum(1 for a in metrics["arrivals"]
               if a["mercado"] in ctx["urgent_names"]
               and a["llegada"] > ctx["deadline"])
    cold_over = max(0.0, metrics["duration_min"] - MAX_TRIP_HOURS * 60)
    elapsed = (metrics["finish"] - ctx["plan_start"]).total_seconds() / 60.0
    shift_over = max(0.0, elapsed - MAX_SHIFT_HOURS * 60)
    return (late, round(cold_over, 2), round(shift_over, 2),
            round(metrics["duration_min"], 2),
            round(trip_cost(metrics), 2))


def _simulate(order: list, ctx: dict, start: datetime):
    """Simula un viaje y devuelve sus metricas y su clave de score.

    Args:
        order: Lista de indices de paradas.
        ctx: Contexto del plan.
        start: Fecha y hora de salida del viaje.

    Returns:
        Una tupla `(metrics, key)`.
    """
    m = route_metrics(order, ctx["boxes"], ctx["matrix"], ctx["all_stops"],
                      start, ctx["vehicle"])
    return m, score_trip(m, ctx)


def two_opt_by_key(order: list, ctx: dict, start: datetime):
    """2-opt que compara con `route_metrics` y la clave de `score_trip`.

    Args:
        order: Lista de indices de paradas.
        ctx: Contexto del plan.
        start: Fecha y hora de salida del viaje.

    Returns:
        Tupla `(best_order, best_metrics, best_key)`.
    """
    best = order[:]
    best_m, best_key = _simulate(best, ctx, start)
    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 1, len(best)):
                cand = best[:i] + list(reversed(best[i:j + 1])) + best[j + 1:]
                m, key = _simulate(cand, ctx, start)
                if key < best_key:
                    best, best_m, best_key, improved = cand, m, key, True
    return best, best_m, best_key


def best_trip_order(indices: list, ctx: dict, start: datetime):
    """Mejor orden de un viaje que sale a la hora `start`.

    Args:
        indices: Lista de indices de paradas del viaje.
        ctx: Contexto del plan.
        start: Fecha y hora de salida del viaje.

    Returns:
        Tupla `(order, metrics, key)` con el mejor orden encontrado.
    """
    memo_key = (tuple(sorted(indices)), start)
    if memo_key in ctx["memo"]:
        return ctx["memo"][memo_key]
    if len(indices) <= MAX_PERMUTATION_STOPS:
        best = None
        for cand in permutations(sorted(indices)):
            m, key = _simulate(list(cand), ctx, start)
            if best is None or key < best[2]:
                best = (list(cand), m, key)
        result = best
    else:
        urgent = [i for i in indices if ctx["all_stops"][i].get("urgente")]
        normal = [i for i in indices if i not in urgent]
        seed = two_opt(urgent + nearest_neighbor_order(normal, ctx["matrix"]),
                       ctx["matrix"])
        result = two_opt_by_key(seed, ctx, start)
    ctx["memo"][memo_key] = result
    return result


def evaluate_sequence(blocks: list, ctx: dict):
    """Simula los viajes en cadena (cada uno sale cuando termina el anterior).

    Args:
        blocks: Lista de bloques de paradas (un bloque por viaje).
        ctx: Contexto del plan.

    Returns:
        Tupla `(plan_key, trips)` con la clave global del plan y la lista
        de viajes simulados.
    """
    clock = ctx["plan_start"]
    trips = []
    for block in blocks:
        order, m, key = best_trip_order(block, ctx, clock)
        trips.append({"order": order, "metrics": m, "start": clock, "key": key})
        clock = m["finish"]
    total_min = sum(t["metrics"]["duration_min"] for t in trips)
    plan_key = (sum(t["key"][0] for t in trips),
                round(sum(t["key"][1] for t in trips), 2),
                round(max(0.0, total_min - MAX_SHIFT_HOURS * 60), 2),
                round(total_min, 2),
                round(sum(t["key"][4] for t in trips), 2))
    return plan_key, trips


def optimize_plan(stops: list, vehicle: str, departure: datetime,
                  matrix: dict, all_stops: list) -> dict:
    """Devuelve el mejor plan para `vehicle` segun `score_trip`.

    Args:
        stops: Lista de paradas.
        vehicle: Identificador del camion.
        departure: Fecha y hora de salida.
        matrix: Matriz de distancias.
        all_stops: Lista de paradas con la planta al inicio.

    Returns:
        Diccionario con `trips`, `key`, `factible`, `problemas`,
        `urgentes_tardios` y `metodo`.
    """
    capacity = VEHICLES[vehicle]["capacidad"]
    greedy = assign_trips(stops, capacity)
    name_to_idx = {p["mercado"]: i for i, p in enumerate(all_stops) if i > 0}
    qty = {i: int(all_stops[i]["cajas"]) for i in name_to_idx.values()}
    ctx = {"matrix": matrix, "all_stops": all_stops, "vehicle": vehicle,
           "boxes": {p["mercado"]: int(p["cajas"]) for p in stops},
           "urgent_names": {p["mercado"] for p in stops if p.get("urgente")},
           "plan_start": departure,
           "deadline": departure.replace(hour=URGENT_DEADLINE_HOUR, minute=0,
                                         second=0, microsecond=0),
           "memo": {}}
    indices = sorted(name_to_idx.values())
    if len(indices) <= MAX_PARTITION_STOPS:
        method = "exhaustivo (repartos x orden de viajes x permutaciones)"
        candidates = (seq for part in set_partitions(indices, capacity, qty)
                      for seq in permutations(part))
    else:
        method = "reparto voraz + 2-opt con ventanas horarias"
        candidates = [[[name_to_idx[p["mercado"]] for p in trip]
                       for trip in greedy]]
    best = None
    for blocks in candidates:
        key, trips = evaluate_sequence([list(b) for b in blocks], ctx)
        if best is None or key < best[0]:
            best = (key, trips)
    key, trips = best
    problems = []
    for t_idx, t in enumerate(trips, start=1):
        m = t["metrics"]
        t["problems"] = []
        if m["duration_min"] > MAX_TRIP_HOURS * 60:
            t["problems"].append(
                f"cadena de frio: {m['duration_min']:.0f} min > "
                f"{MAX_TRIP_HOURS * 60:.0f}"
            )
        elapsed = (m["finish"] - departure).total_seconds() / 60.0
        if elapsed > MAX_SHIFT_HOURS * 60:
            t["problems"].append(
                f"jornada acumulada: {elapsed:.0f} min > "
                f"{MAX_SHIFT_HOURS * 60:.0f}"
            )
        if m["window_violations"]:
            t["problems"].append(
                f"{m['window_violations']} parada(s) sin ventana de descarga valida"
            )
        problems += [f"Viaje {t_idx}: {x}" for x in t["problems"]]
    late = [a["mercado"] for t in trips for a in t["metrics"]["arrivals"]
            if a["mercado"] in ctx["urgent_names"]
            and a["llegada"] > ctx["deadline"]]
    return {"trips": trips, "key": key, "factible": not problems,
            "problemas": problems, "urgentes_tardios": late, "metodo": method}
