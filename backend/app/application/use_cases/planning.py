"""Casos de uso de planificación CVRP. `network` y `maps` son puertos."""


from datetime import datetime
from itertools import permutations

from app.domain.routes.heuristics import exact_order, set_partitions
from app.domain.routes.optimizer import optimize_plan, trip_cost
from app.domain.routes.rules import (COST_HOUR, COST_KM, FIXED_COST,
                                     URGENT_DEADLINE_HOUR, VEHICLES)
from app.domain.routes.schedule import (check_restrictions, route_metrics,
                                        validate_route_input)


def plan_dispatch(network, stops: list, vehicle: str, departure_text: str,
                  exact_compare: bool = True) -> tuple:
    """Plan de un camión, sin mapa.

    Returns:
        `(resumen, viajes, route_details)`; los dos últimos alimentan el mapa,
        de modo que la ruta no se recalcula.
    """
    v, departure = validate_route_input(stops, vehicle, departure_text)
    warnings = check_restrictions(vehicle, departure, stops)
    matrix, paths, all_stops = network.distance_matrix(stops)
    plan = optimize_plan(stops, vehicle, departure, matrix, all_stops)

    route_details, summaries = [], []
    total_km = total_min = total_cost = 0.0
    for t_idx, t in enumerate(plan["trips"], start=1):
        order, metrics = t["order"], t["metrics"]
        trip_indices = sorted(order)
        boxes = {all_stops[i]["mercado"]: int(all_stops[i]["cajas"])
                 for i in trip_indices}
        if exact_compare and len(order) <= 8:
            optimum, optimum_km = exact_order(trip_indices, matrix)
            chosen_km = sum(matrix[a, b]
                            for a, b in zip([0] + order, order + [0]))
            comparison = {
                "heuristic_km": round(chosen_km, 2),
                "exact_km": round(optimum_km, 2),
                "gap_percent": round((chosen_km - optimum_km) / optimum_km * 100, 2)
                               if optimum_km else 0,
                "nota": ("heuristic_km = orden elegido (optimiza tiempo/ventanas); "
                         "exact_km = minimo solo en km"),
            }
        else:
            comparison = None
        ordered_stops = [all_stops[i] for i in order]
        full_path = []
        chain = [0] + order + [0]
        for a, b in zip(chain, chain[1:]):
            segment = paths[a, b]
            full_path.extend(segment if not full_path else segment[1:])
        cost = trip_cost(metrics)
        total_km += metrics["km"]
        total_min += metrics["duration_min"]
        total_cost += cost
        route_details.append({
            "ordered_stops": ordered_stops,
            "node_path": full_path,
            "camion": vehicle,
        })
        summaries.append({
            "viaje": t_idx,
            "mercados": [{"mercado": p["mercado"], "cajas": p["cajas"]}
                         for p in ordered_stops],
            "cajas_totales": sum(boxes.values()),
            "capacidad": v["capacidad"],
            "km": round(metrics["km"], 2),
            "minutos": round(metrics["duration_min"], 1),
            "espera_minutos": round(metrics["waiting_min"], 1),
            "costo_usd": round(cost, 2),
            "comparacion": comparison,
            "factible": not t["problems"],
            "incumplimientos": t["problems"],
            "inicio": t["start"].strftime("%H:%M"),
            "fin_estimado": metrics["finish"].strftime("%H:%M"),
            "llegadas_estimadas": [
                {"mercado": a["mercado"],
                 "hora": a["llegada"].strftime("%H:%M"),
                 "espera_minutos": a["espera_min"]}
                for a in metrics["arrivals"]
            ],
        })
    trips = [[all_stops[i] for i in t["order"]] for t in plan["trips"]]

    alternatives = []
    if not plan["factible"]:
        warnings.append(
            "EL PLAN NO ES FACTIBLE con " + vehicle + ": "
            + "; ".join(plan["problemas"])
        )
        for other in VEHICLES:
            if other == vehicle:
                continue
            try:
                alt = optimize_plan(stops, other, departure, matrix, all_stops)
            except ValueError:
                continue
            if alt["factible"]:
                alternatives.append({
                    "camion": other,
                    "placa": VEHICLES[other]["placa"],
                    "numero_viajes": len(alt["trips"]),
                    "minutos": round(sum(t["metrics"]["duration_min"]
                                         for t in alt["trips"]), 1),
                    "costo_usd": round(sum(trip_cost(t["metrics"])
                                           for t in alt["trips"]), 2),
                })
        if not alternatives:
            warnings.append(
                "Ningun otro camion logra un plan factible a esa hora de "
                "salida; considerar otra hora o dividir la entrega."
            )
    if plan["urgentes_tardios"]:
        warnings.append(
            f"Urgentes entregados despues de las {URGENT_DEADLINE_HOUR:02d}:00: "
            + ", ".join(plan["urgentes_tardios"])
        )
    summary = {
        "camion": vehicle,
        "placa": v["placa"],
        "capacidad_por_viaje": v["capacidad"],
        "demanda_total": sum(int(p["cajas"]) for p in stops),
        "numero_viajes": len(plan["trips"]),
        "viajes": summaries,
        "total_km": round(total_km, 2),
        "total_minutos": round(total_min, 1),
        "costo_total_usd": round(total_cost, 2),
        "factible": plan["factible"],
        "metodo_optimizacion": plan["metodo"],
        "alternativas": alternatives,
        "advertencias": warnings,
    }
    return summary, trips, route_details


def calculate_dispatch(network, maps, stops: list, vehicle: str,
                       departure_text: str, exact_compare: bool = True,
                       generar_mapa: bool = True) -> dict:
    """Plan completo de un camión, con su mapa individual opcional."""
    summary, trips, route_details = plan_dispatch(
        network, stops, vehicle, departure_text, exact_compare)
    osm_path = local_path = None
    if generar_mapa:
        try:
            osm_path, local_path = maps.make_map(trips, route_details)
        except Exception as exc:
            print(f"[calculate_dispatch] No se pudo generar el mapa: {exc}")
    summary["mapa_html"] = local_path        # version descargable (sin OSM)
    summary["mapa_osm_html"] = osm_path      # version con OSM (para mostrar)
    return summary


def calculate_multiple_dispatches(network, maps, camiones: list, departure_text: str) -> dict:
    """Calcula el plan de varios camiones y genera un solo mapa con todas las rutas.

    Cada camion se calcula por separado con ``calculate_dispatch``, pero el
    mapa final se genera una sola vez con todas las rutas juntas, usando un
    color distinto por camion. Asi el usuario ve un solo mapa con las tres
    rutas en lugar de tres mapas separados.

    Args:
        camiones: Lista de diccionarios, cada uno con:
            - ``camion``: identificador del camion (LA-01, LA-02, LA-03).
            - ``paradas``: lista de paradas con mercado, lat, lon, cajas, urgente.
        departure_text: Fecha y hora de salida en formato AAAA-MM-DD HH:MM.

    Returns:
        Diccionario con:
        - ``camiones``: lista con el plan de cada camion (igual al retorno de
          ``calculate_dispatch``, pero sin mapa individual).
        - ``total_km``, ``total_minutos``, ``costo_total_usd``: totales sumados.
        - ``mapa_html``: ruta al HTML con OSM (para mostrar en la app).
        - ``mapa_osm_html``: alias de ``mapa_html`` para compatibilidad.
        - ``mapa_local_html``: ruta al HTML sin OSM (para descargar).
        - ``advertencias``: lista de advertencias globales.
    """
    if not camiones:
        raise ValueError("Debe indicar al menos un camion.")

    planes = []
    route_details_all = []
    trips_all = []
    total_km = total_min = total_cost = 0.0
    advertencias = []

    for entrada in camiones:
        camion = entrada.get("camion")
        paradas = entrada.get("paradas") or []
        if not camion or not paradas:
            advertencias.append(
                f"Se omitio un camion sin identificador o sin paradas."
            )
            continue
        try:
            plan, trips, route_details = plan_dispatch(
                network, paradas, camion, departure_text, exact_compare=False)
        except ValueError as exc:
            advertencias.append(f"{camion}: {exc}")
            continue
        planes.append(plan)
        total_km += plan.get("total_km", 0)
        total_min += plan.get("total_minutos", 0)
        total_cost += plan.get("costo_total_usd", 0)
        advertencias.extend(plan.get("advertencias", []))
        trips_all.extend(trips)
        route_details_all.extend(route_details)

    if not planes:
        raise ValueError("Ningun camion pudo calcularse. " + " ".join(advertencias))

    # Generar un solo mapa con todas las rutas juntas.
    try:
        osm_path, local_path = maps.make_map_multi(trips_all, route_details_all)
    except Exception as exc:
        print(f"[calculate_multiple_dispatches] No se pudo generar el mapa: {exc}")
        osm_path, local_path = None, None

    return {
        "camiones": planes,
        "total_km": round(total_km, 2),
        "total_minutos": round(total_min, 1),
        "costo_total_usd": round(total_cost, 2),
        "mapa_html": osm_path,
        "mapa_osm_html": osm_path,
        "mapa_local_html": local_path,
        "advertencias": advertencias,
    }


def comparar_con_exacto(network, stops: list, vehicle: str,
                        departure_text: str) -> dict:
    """Compara el plan del optimizador contra la mejor solucion exacta.

    Util para el analisis de la seccion E8 de la auditoria. Prueba todas
    las particiones y todos los ordenes posibles.

    Args:
        stops: Lista de paradas.
        vehicle: Identificador del camion.
        departure_text: Fecha y hora en formato AAAA-MM-DD HH:MM.

    Returns:
        Diccionario con `heuristico`, `exacto` y los gaps porcentuales
        de kilometros, minutos y costo.
    """
    v, departure = validate_route_input(stops, vehicle, departure_text)
    matrix, paths, all_stops = network.distance_matrix(stops)

    plan = optimize_plan(stops, vehicle, departure, matrix, all_stops)
    heuristic = {
        "km": sum(t["metrics"]["km"] for t in plan["trips"]),
        "min": sum(t["metrics"]["duration_min"] for t in plan["trips"]),
        "usd": sum(trip_cost(t["metrics"]) for t in plan["trips"]),
        "factible": plan["factible"],
    }

    capacity = VEHICLES[vehicle]["capacidad"]
    name_to_idx = {p["mercado"]: i for i, p in enumerate(all_stops) if i > 0}
    qty = {i: int(all_stops[i]["cajas"]) for i in name_to_idx.values()}
    indices = sorted(name_to_idx.values())

    mejor = None
    for particion in set_partitions(indices, capacity, qty):
        for orden_viajes in permutations(particion):
            clock = departure
            total_km = total_min = 0
            for viaje in orden_viajes:
                mejor_orden = min(
                    permutations(viaje),
                    key=lambda o: sum(matrix[a, b]
                                      for a, b in zip([0] + list(o),
                                                      list(o) + [0])),
                )
                metrics = route_metrics(
                    list(mejor_orden),
                    {p["mercado"]: int(p["cajas"]) for p in stops},
                    matrix, all_stops, clock, vehicle,
                )
                total_km += metrics["km"]
                total_min += metrics["duration_min"]
                clock = metrics["finish"]
            usd = (total_km * COST_KM + total_min / 60 * COST_HOUR
                   + len(orden_viajes) * FIXED_COST)
            if mejor is None or total_min < mejor["min"]:
                mejor = {"km": total_km, "min": total_min, "usd": usd}

    gap_km = ((heuristic["km"] - mejor["km"]) / mejor["km"] * 100
              if mejor["km"] else 0)
    gap_min = ((heuristic["min"] - mejor["min"]) / mejor["min"] * 100
               if mejor["min"] else 0)
    gap_usd = ((heuristic["usd"] - mejor["usd"]) / mejor["usd"] * 100
               if mejor["usd"] else 0)
    return {
        "heuristico": heuristic,
        "exacto": mejor,
        "gap_km_pct": round(gap_km, 2),
        "gap_min_pct": round(gap_min, 2),
        "gap_usd_pct": round(gap_usd, 2),
    }
