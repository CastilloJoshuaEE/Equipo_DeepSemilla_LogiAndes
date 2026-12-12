from itertools import permutations, combinations
from datetime import datetime, timedelta
from pathlib import Path
import json
import networkx as nx
import osmnx as ox
import folium
from langchain_core.tools import tool
from .config import GRAPH_FILE, OUTPUT_DIR, PLANT, VEHICLES

ZONE_A = {"central", "san roque", "san francisco", "santa clara", "arenas"}
ZONE_B = {"iñaquito", "la floresta", "américa", "vicentina"}
ZONE_SPEED = {"A": 12.0, "B": 20.0, "C": 35.0}
FIXED_COST = 12.0
COST_KM = 0.85
COST_HOUR = 6.50
MAX_TRIP_HOURS = 4.0
MAX_SHIFT_HOURS = 8.0
# Supuesto (a confirmar con la política): un urgente llega "tarde" si llega
# después de esta hora del día de salida.
URGENT_DEADLINE_HOUR = 8
# Hasta este número de paradas se evalúan todas las permutaciones de un viaje
# y todos los repartos posibles; por encima se usa 2-opt con el mismo criterio.
MAX_PERMUTATION_STOPS = 6
MAX_PARTITION_STOPS = 6

_GRAPH = None
def load_graph():
    global _GRAPH
    if _GRAPH is None:
        if not GRAPH_FILE.exists():
            raise FileNotFoundError(f"No existe el grafo vial: {GRAPH_FILE}")
        _GRAPH = ox.load_graphml(GRAPH_FILE)
    return _GRAPH

def zone_for(name):
    n = name.strip().lower()
    if n in ZONE_A: return "A"
    if n in ZONE_B: return "B"
    return "C"

def nearest_node(G, lat, lon):
    return ox.distance.nearest_nodes(G, X=float(lon), Y=float(lat))

def distance_matrix(G, stops):
    """Dijkstra sobre longitudes reales del grafo; devuelve km y caminos."""
    all_stops = [PLANT] + stops
    nodes = [nearest_node(G, p["lat"], p["lon"]) for p in all_stops]
    matrix, paths = {}, {}
    for i, source in enumerate(nodes):
        lengths, node_paths = nx.single_source_dijkstra(
            G, source, weight="length")
        for j, target in enumerate(nodes):
            if target not in lengths:
                raise ValueError(f"No existe conexión vial entre {all_stops[i]['mercado']} y {all_stops[j]['mercado']}.")
            matrix[i, j] = lengths[target] / 1000.0
            paths[i, j] = node_paths[target]
    return matrix, paths, all_stops

def estimate_leg_minutes(km, from_place, to_place, departure):
    # Velocidad de planificación basada en la zona de destino; aproxima el
    # tiempo de circulación sin afirmar velocidades reales en cada arista.
    zone = zone_for(to_place["mercado"])
    speed = ZONE_SPEED[zone]
    if zone == "B" and ((7 <= departure.hour < 9) or
                        (17 <= departure.hour < 19)):
        speed = 12.0
    return km / speed * 60.0

def unload_minutes(boxes):
    return 15.0 + boxes / 10.0

def arrival_allowed(place, arrival, vehicle, boxes):
    zone = zone_for(place["mercado"])
    hour = arrival.hour + arrival.minute / 60
    end_time = arrival + timedelta(minutes=unload_minutes(boxes))
    end_hour = end_time.hour + end_time.minute / 60
    if zone == "A":
        allowed = ((5 <= hour and end_hour <= 9) or
                   (20 <= hour and end_hour <= 22))
        if vehicle == "LA-03" and boxes <= 40 and 14 <= hour and end_hour <= 16:
            allowed = True
    elif zone == "B":
        allowed = not ((hour < 9 and end_hour > 7) or
                       (hour < 19 and end_hour > 17))
    else:
        allowed = True

    v = VEHICLES[vehicle]
    weekday = arrival.weekday()
    restricted = {0: {"1","2"}, 1: {"3","4"}, 2: {"5","6"},
                  3: {"7","8"}, 4: {"9","0"}}
    if zone in {"A", "B"} and weekday <= 4 and v["placa"][-1] in restricted[weekday]:
        if (hour < 9.5 and end_hour > 6) or (hour < 20 and end_hour > 16):
            allowed = False
    return allowed

def route_metrics(order, boxes_by_name, matrix, all_stops, departure, vehicle):
    # Dijkstra entrega distancias de red; los tiempos incluyen circulación,
    # esperas por ventanas de descarga y descarga fija por mercado.
    current = 0
    km_total = drive_min = unload_min = waiting_min = 0.0
    window_violations = 0
    clock = departure
    arrivals = []
    for idx in order:
        destination = all_stops[idx]
        km = matrix[current, idx]
        km_total += km
        drive = estimate_leg_minutes(km, all_stops[current], destination, clock)
        drive_min += drive
        clock += timedelta(minutes=drive)

        # Espera fuera de la zona hasta que se abra una ventana permitida.
        wait = 0
        qty = boxes_by_name[destination["mercado"]]
        while not arrival_allowed(destination, clock, vehicle, qty) and wait < 24*60:
            clock += timedelta(minutes=1)
            wait += 1
        waiting_min += wait
        window_ok = arrival_allowed(destination, clock, vehicle, qty)
        if not window_ok:
            window_violations += 1
        arrivals.append({"mercado": destination["mercado"],
                         "llegada": clock, "zona": zone_for(destination["mercado"]),
                         "espera_min": wait, "ventana_ok": window_ok})
        unload = unload_minutes(qty)
        unload_min += unload
        clock += timedelta(minutes=unload)
        current = idx

    km = matrix[current, 0]
    km_total += km
    drive = estimate_leg_minutes(km, all_stops[current], all_stops[0], clock)
    drive_min += drive
    clock += timedelta(minutes=drive)
    return {"km": km_total, "drive_min": drive_min,
            "unload_min": unload_min, "waiting_min": waiting_min,
            "duration_min": drive_min + unload_min + waiting_min,
            "finish": clock, "arrivals": arrivals,
            "window_violations": window_violations}

def nearest_neighbor_order(indices, matrix):
    remaining = set(indices)
    order, current = [], 0
    while remaining:
        nxt = min(remaining, key=lambda j: matrix[current, j])
        order.append(nxt)
        remaining.remove(nxt)
        current = nxt
    return order

def two_opt(order, matrix):
    best = order[:]
    def length(seq):
        chain = [0] + seq + [0]
        return sum(matrix[chain[i], chain[i+1]] for i in range(len(chain)-1))
    improved = True
    while improved:
        improved = False
        for i in range(len(best)-1):
            for j in range(i+1, len(best)):
                candidate = best[:i] + list(reversed(best[i:j+1])) + best[j+1:]
                if length(candidate) + 1e-9 < length(best):
                    best, improved = candidate, True
    return best

def exact_order(indices, matrix):
    """Óptimo exacto de orden para un viaje mediante permutaciones."""
    best_order, best_cost = None, float("inf")
    for candidate in permutations(indices):
        chain = (0,) + candidate + (0,)
        cost = sum(matrix[chain[i], chain[i+1]] for i in range(len(chain)-1))
        if cost < best_cost:
            best_order, best_cost = list(candidate), cost
    return best_order, best_cost

def assign_trips(stops, capacity):
    # Prioridad definida por política: urgente, Zona A, y demanda descendente.
    ordered = sorted(stops, key=lambda p: (
        not bool(p.get("urgente", False)),
        zone_for(p["mercado"]) != "A",
        -int(p["cajas"])))
    trips, current, used = [], [], 0
    for p in ordered:
        qty = int(p["cajas"])
        if qty > capacity:
            raise ValueError(f"El pedido de {p['mercado']} ({qty} cajas) supera la capacidad por viaje ({capacity}). No se divide el pedido.")
        if current and used + qty > capacity:
            trips.append(current)
            current, used = [], 0
        current.append(p)
        used += qty
    if current: trips.append(current)
    return trips

def validate_route_input(stops, vehicle, departure_text):
    """Valida tipos y formatos. Devuelve (VEHICLES[vehicle], datetime) o lanza
    ValueError con un mensaje en español claro, sin texto crudo de Python."""
    errores = []

    # Camión válido
    if vehicle not in VEHICLES:
        errores.append(f"camión '{vehicle}' no reconocido. Use uno de {sorted(VEHICLES)}")

    # Lista de paradas no vacía
    if not stops:
        errores.append("la lista de paradas está vacía")

    # Fecha y hora parseables
    try:
        departure = datetime.strptime(departure_text, "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        errores.append(f"fecha_hora_salida '{departure_text}' inválida. Use AAAA-MM-DD HH:MM")
        departure = None

    # Validar cada parada
    vistos = set()
    for p in (stops or []):
        nombre = p.get("mercado", "")
        if not nombre:
            errores.append("hay una parada sin nombre de mercado")
            continue
        if nombre.strip().lower() in vistos:
            errores.append(f"mercado repetido: {nombre}")
        vistos.add(nombre.strip().lower())

        if p.get("lat") is None or p.get("lon") is None:
            errores.append(f"faltan coordenadas de {nombre}")

        cajas = p.get("cajas")
        if isinstance(cajas, str):
            # Aceptar '80' como 80, pero rechazar 'diez' con mensaje claro
            try:
                p["cajas"] = int(cajas)
            except ValueError:
                errores.append(f"cajas de {nombre} debe ser un número entero, recibido '{cajas}'")
                continue
        if not (isinstance(cajas, int) and not isinstance(cajas, bool) and cajas > 0):
            errores.append(f"cantidad inválida para {nombre}: {cajas}")

    if errores:
        raise ValueError("No se puede calcular la ruta: " + "; ".join(errores))
    return VEHICLES[vehicle], departure

def check_restrictions(vehicle, departure, stops):
    """Evalúa pico y placa en la hora de salida Y en cada llegada estimada.
    Devuelve advertencias si alguna llegada cae en horario restringido."""
    v = VEHICLES[vehicle]
    warnings = []
    weekday = departure.weekday()
    plate_end = v["placa"][-1]
    restricted = {0: {"1","2"}, 1: {"3","4"}, 2: {"5","6"},
                  3: {"7","8"}, 4: {"9","0"}}
    if weekday > 4:
        return warnings  # sábado y domingo no aplica

    # Horarios de pico y placa: 06:00-09:30 y 16:00-20:00
    def en_pico(hora_decimal):
        return (6.0 <= hora_decimal < 9.5) or (16.0 <= hora_decimal < 20.0)

    # 1. Revisar la hora de salida
    salida_decimal = departure.hour + departure.minute / 60
    if plate_end in restricted[weekday] and en_pico(salida_decimal):
        if any(zone_for(p["mercado"]) in {"A","B"} for p in stops):
            warnings.append(
                f"PICO Y PLACA: {vehicle} ({v['placa']}) sale a las "
                f"{departure.strftime('%H:%M')} con placa restringida en zonas A/B."
            )

    # 2. Revisar cada llegada estimada (requiere simular el viaje)
    #    Se simula con route_metrics para cada viaje del plan tentativo.
    #    Esta simulación se hace en calculate_dispatch después de optimize_plan,
    #    así que aquí solo marcamos la placa como restringida para que el
    #    llamador decida si las llegadas caen en pico.
    if plate_end in restricted[weekday]:
        warnings.append(
            f"PLACA RESTRINGIDA HOY ({vehicle} = {v['placa']}, termina en {plate_end}): "
            f"no puede circular en zonas A/B entre 06:00-09:30 y 16:00-20:00. "
            f"Verificar que ninguna llegada caiga en ese horario."
        )
    return warnings
def sugerir_camiones_alternativos(stops, departure, matrix, all_stops, camion_original):
    """Evalúa los otros camiones y devuelve los viables ordenados por costo."""
    alternativas = []
    for otro in VEHICLES:
        if otro == camion_original:
            continue
        try:
            plan = optimize_plan(stops, otro, departure, matrix, all_stops)
        except ValueError:
            continue
        if plan["factible"]:
            minutos = sum(t["metrics"]["duration_min"] for t in plan["trips"])
            costo = sum(trip_cost(t["metrics"]) for t in plan["trips"])
            alternativas.append({
                "camion": otro,
                "placa": VEHICLES[otro]["placa"],
                "viajes": len(plan["trips"]),
                "minutos": round(minutos, 1),
                "costo_usd": round(costo, 2),
            })
    return sorted(alternativas, key=lambda x: x["costo_usd"])
def make_map(trips, route_details, filename="mapa_despacho.html"):
    """Genera un mapa sin teselas externas.

    El fondo se dibuja con la red vial del GraphML que ya acompaña al proyecto.
    Así, el HTML no solicita mosaicos al servidor público de OpenStreetMap y
    evita el error HTTP 403 por uso de sus servidores de teselas.
    """
    OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
    G = load_graph()

    # Reunir coordenadas de la planta, las paradas y el recorrido calculado.
    all_lat = [float(PLANT["lat"])]
    all_lon = [float(PLANT["lon"])]
    for detail in route_details:
        for node in detail["node_path"]:
            all_lat.append(float(G.nodes[node]["y"]))
            all_lon.append(float(G.nodes[node]["x"]))
        for place in detail["ordered_stops"]:
            all_lat.append(float(place["lat"]))
            all_lon.append(float(place["lon"]))

    # Margen alrededor del recorrido para mostrar calles cercanas.
    lat_span = max(all_lat) - min(all_lat) if all_lat else 0
    lon_span = max(all_lon) - min(all_lon) if all_lon else 0
    pad_lat = max(0.004, lat_span * 0.08)
    pad_lon = max(0.004, lon_span * 0.08)
    min_lat, max_lat = min(all_lat) - pad_lat, max(all_lat) + pad_lat
    min_lon, max_lon = min(all_lon) - pad_lon, max(all_lon) + pad_lon

    # Mapa sin tiles: el fondo cartográfico se construye con el grafo local.
    center = [(min_lat + max_lat) / 2, (min_lon + max_lon) / 2]
    m = folium.Map(location=center, zoom_start=13, tiles=None,
                   control_scale=True, prefer_canvas=True)

    # Seleccionar nodos del grafo dentro del área de los despachos.
    nodes_in_view = {
        node for node, data in G.nodes(data=True)
        if min_lat <= float(data.get("y", 999)) <= max_lat
        and min_lon <= float(data.get("x", 999)) <= max_lon
    }

    # Dibujar las calles locales como una sola capa GeoJSON. Se omiten aristas
    # duplicadas del grafo dirigido para reducir el tamaño del HTML.
    road_features = []
    seen_edges = set()
    for u, v, data in G.edges(data=True):
        if u not in nodes_in_view or v not in nodes_in_view:
            continue
        edge_key = (min(u, v), max(u, v))
        if edge_key in seen_edges:
            continue
        seen_edges.add(edge_key)

        geometry = data.get("geometry")
        if geometry is not None and hasattr(geometry, "coords"):
            coordinates = [[float(x), float(y)] for x, y in geometry.coords]
        else:
            coordinates = [
                [float(G.nodes[u]["x"]), float(G.nodes[u]["y"])],
                [float(G.nodes[v]["x"]), float(G.nodes[v]["y"])],
            ]
        if len(coordinates) >= 2:
            road_features.append({
                "type": "Feature",
                "properties": {"tipo": "calle"},
                "geometry": {"type": "LineString", "coordinates": coordinates},
            })

    if road_features:
        folium.GeoJson(
            {"type": "FeatureCollection", "features": road_features},
            name="Calles del grafo local",
            style_function=lambda feature: {
                "color": "#aab4be", "weight": 1.2, "opacity": 0.75
            },
            control=True,
        ).add_to(m)

    folium.Marker([PLANT["lat"], PLANT["lon"]],
        tooltip="Planta LogiAndes", popup="Inicio y fin de los viajes",
        icon=folium.Icon(color="black", icon="industry", prefix="fa")).add_to(m)

    palette = ["blue", "green", "purple", "orange", "red"]
    for t_index, (trip, detail) in enumerate(zip(trips, route_details)):
        color = palette[t_index % len(palette)]
        coords = [(float(G.nodes[node]["y"]), float(G.nodes[node]["x"]))
                  for node in detail["node_path"]]
        folium.PolyLine(coords, color=color, weight=5, opacity=0.9,
                        tooltip=f"Viaje {t_index+1}").add_to(m)
        for pos, place in enumerate(detail["ordered_stops"], start=1):
            folium.Marker([place["lat"], place["lon"]],
                tooltip=f"Viaje {t_index+1} – Parada {pos}: {place['mercado']}",
                popup=f"{place['mercado']}<br>Cajas: {place['cajas']}",
                icon=folium.DivIcon(html=(
                    f'<div style="background:{color};color:white;border-radius:50%;'
                    f'width:26px;height:26px;text-align:center;font-weight:bold;'
                    f'line-height:26px">{pos}</div>'))).add_to(m)

    # Atribución visible: el trazado de calles procede de OpenStreetMap y se
    # representa desde el GraphML local, no desde su servidor de teselas.
    attribution = folium.Element(
        '<div style="position:fixed;bottom:8px;left:8px;z-index:9999;'
        'background:rgba(255,255,255,.92);padding:4px 7px;border:1px solid #bbb;'
        'font-size:11px">Calles: '
        '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
        '© OpenStreetMap contributors</a> · Grafo local del proyecto</div>'
    )
    m.get_root().html.add_child(attribution)
    folium.LayerControl(collapsed=False).add_to(m)
    m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])

    path = OUTPUT_DIR / filename
    m.save(str(path))
    return str(path)

# ==========================================================================
# Optimización consciente de ventanas horarias (corrección E3)
# ==========================================================================

def trip_cost(metrics):
    return (metrics["km"] * COST_KM
            + metrics["duration_min"] / 60.0 * COST_HOUR + FIXED_COST)

def score_trip(metrics, ctx):
    """Clave lexicográfica (menor es mejor) para un viaje ya simulado:
    urgentes tardíos, exceso de cadena de frío, exceso de jornada acumulada,
    minutos y costo. Los excesos se miden en minutos para que, si no existe
    plan factible, se prefiera el menos malo."""
    late = sum(1 for a in metrics["arrivals"]
               if a["mercado"] in ctx["urgent_names"]
               and a["llegada"] > ctx["deadline"])
    cold_over = max(0.0, metrics["duration_min"] - MAX_TRIP_HOURS * 60)
    elapsed = (metrics["finish"] - ctx["plan_start"]).total_seconds() / 60.0
    shift_over = max(0.0, elapsed - MAX_SHIFT_HOURS * 60)
    return (late, round(cold_over, 2), round(shift_over, 2),
            round(metrics["duration_min"], 2), round(trip_cost(metrics), 2))

def _simulate(order, ctx, start):
    m = route_metrics(order, ctx["boxes"], ctx["matrix"], ctx["all_stops"],
                      start, ctx["vehicle"])
    return m, score_trip(m, ctx)

def two_opt_by_key(order, ctx, start):
    """2-opt que compara con route_metrics y la clave de score_trip."""
    best = order[:]
    best_m, best_key = _simulate(best, ctx, start)
    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 1, len(best)):
                cand = best[:i] + list(reversed(best[i:j+1])) + best[j+1:]
                m, key = _simulate(cand, ctx, start)
                if key < best_key:
                    best, best_m, best_key, improved = cand, m, key, True
    return best, best_m, best_key

def best_trip_order(indices, ctx, start):
    """Mejor orden de un viaje que sale a la hora `start`."""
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

def evaluate_sequence(blocks, ctx):
    """Simula los viajes en cadena (cada uno sale cuando termina el anterior)."""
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

def set_partitions(items, capacity, qty):
    """Repartos de `items` en viajes que respetan la capacidad."""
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

def optimize_plan(stops, vehicle, departure, matrix, all_stops):
    """Devuelve el mejor plan para `vehicle`: reparto, orden de viajes y de
    paradas elegidos por la clave de score_trip, no por kilómetros."""
    capacity = VEHICLES[vehicle]["capacidad"]
    greedy = assign_trips(stops, capacity)          # valida pedidos > capacidad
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
        candidates = [[[name_to_idx[p["mercado"]] for p in trip] for trip in greedy]]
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
            t["problems"].append(f"cadena de frío: {m['duration_min']:.0f} min > {MAX_TRIP_HOURS*60:.0f}")
        elapsed = (m["finish"] - departure).total_seconds() / 60.0
        if elapsed > MAX_SHIFT_HOURS * 60:
            t["problems"].append(f"jornada acumulada: {elapsed:.0f} min > {MAX_SHIFT_HOURS*60:.0f}")
        if m["window_violations"]:
            t["problems"].append(f"{m['window_violations']} parada(s) sin ventana de descarga válida")
        problems += [f"Viaje {t_idx}: {x}" for x in t["problems"]]
    late = [a["mercado"] for t in trips for a in t["metrics"]["arrivals"]
            if a["mercado"] in ctx["urgent_names"] and a["llegada"] > ctx["deadline"]]
    return {"trips": trips, "key": key, "factible": not problems,
            "problemas": problems, "urgentes_tardios": late, "metodo": method}

def calculate_dispatch(stops, vehicle, departure_text, exact_compare=True):
    v, departure = validate_route_input(stops, vehicle, departure_text)
    warnings = check_restrictions(vehicle, departure, stops)
    G = load_graph()
    matrix, paths, all_stops = distance_matrix(G, stops)
    plan = optimize_plan(stops, vehicle, departure, matrix, all_stops)

    route_details, summaries = [], []
    total_km = total_min = total_cost = 0.0
    for t_idx, t in enumerate(plan["trips"], start=1):
        order, metrics = t["order"], t["metrics"]
        trip_indices = sorted(order)
        boxes = {all_stops[i]["mercado"]: int(all_stops[i]["cajas"]) for i in trip_indices}
        if exact_compare and len(order) <= 8:
            optimum, optimum_km = exact_order(trip_indices, matrix)
            chosen_km = sum(matrix[a, b] for a, b in zip([0] + order, order + [0]))
            comparison = {"heuristic_km": round(chosen_km, 2),
                          "exact_km": round(optimum_km, 2),
                          "gap_percent": round((chosen_km - optimum_km) / optimum_km * 100, 2) if optimum_km else 0,
                          "nota": "heuristic_km = orden elegido (optimiza tiempo/ventanas); exact_km = mínimo solo en km"}
        else:
            comparison = None
        ordered_stops = [all_stops[i] for i in order]
        full_path = []
        chain = [0] + order + [0]
        for a, b in zip(chain, chain[1:]):
            segment = paths[a, b]
            full_path.extend(segment if not full_path else segment[1:])
        cost = trip_cost(metrics)
        total_km += metrics["km"]; total_min += metrics["duration_min"]; total_cost += cost
        route_details.append({"ordered_stops": ordered_stops, "node_path": full_path})
        summaries.append({
            "viaje": t_idx, "mercados": [{"mercado": p["mercado"], "cajas": p["cajas"]} for p in ordered_stops],
            "cajas_totales": sum(boxes.values()), "capacidad": v["capacidad"],
            "km": round(metrics["km"], 2), "minutos": round(metrics["duration_min"], 1),
            "espera_minutos": round(metrics["waiting_min"], 1),
            "costo_usd": round(cost, 2), "comparacion": comparison,
            "factible": not t["problems"], "incumplimientos": t["problems"],
            "inicio": t["start"].strftime("%H:%M"), "fin_estimado": metrics["finish"].strftime("%H:%M"),
            "llegadas_estimadas": [{"mercado": a["mercado"], "hora": a["llegada"].strftime("%H:%M"),
                                    "espera_minutos": a["espera_min"]} for a in metrics["arrivals"]]
        })
    trips = [[all_stops[i] for i in t["order"]] for t in plan["trips"]]

    alternatives = []
    if not plan["factible"]:
        warnings.append("EL PLAN NO ES FACTIBLE con " + vehicle + ": " + "; ".join(plan["problemas"]))
        for other in VEHICLES:
            if other == vehicle:
                continue
            try:
                alt = optimize_plan(stops, other, departure, matrix, all_stops)
            except ValueError:
                continue
            if alt["factible"]:
                alternatives.append({
                    "camion": other, "placa": VEHICLES[other]["placa"],
                    "numero_viajes": len(alt["trips"]),
                    "minutos": round(sum(t["metrics"]["duration_min"] for t in alt["trips"]), 1),
                    "costo_usd": round(sum(trip_cost(t["metrics"]) for t in alt["trips"]), 2)})
        if not alternatives:
            warnings.append("Ningún otro camión logra un plan factible a esa hora de salida; considerar otra hora o dividir la entrega.")
    if plan["urgentes_tardios"]:
        warnings.append(f"Urgentes entregados después de las {URGENT_DEADLINE_HOUR:02d}:00: " + ", ".join(plan["urgentes_tardios"]))

    map_path = make_map(trips, route_details)
    return {"camion": vehicle, "placa": v["placa"], "capacidad_por_viaje": v["capacidad"],
        "demanda_total": sum(int(p["cajas"]) for p in stops), "numero_viajes": len(plan["trips"]),
        "viajes": summaries, "total_km": round(total_km, 2),
        "total_minutos": round(total_min, 1), "costo_total_usd": round(total_cost, 2),
        "factible": plan["factible"], "metodo_optimizacion": plan["metodo"],
        "alternativas": alternatives,
        "advertencias": warnings, "mapa_html": map_path}


@tool
def calcular_ruta_despacho(paradas: list[dict], camion: str, fecha_hora_salida: str) -> str:
    """Calcula un despacho CVRP sobre el grafo real de Quito."""
    try:
        result = calculate_dispatch(paradas, camion, fecha_hora_salida)
        return json.dumps(result, ensure_ascii=False, indent=2)
    except ValueError as exc:
        # Mensaje de validación claro para el usuario, no texto crudo de Python
        return f"ERROR DE VALIDACIÓN: {exc}"
    except Exception as exc:
        return f"ERROR AL CALCULAR LA RUTA: {type(exc).__name__}: {exc}"

def comparar_con_exacto(stops, vehicle, departure_text):
    """Compara el plan del optimizador contra la mejor solución exacta
    (todas las particiones × todos los órdenes). Útil para E8."""
    from itertools import permutations
    from .config import VEHICLES

    v, departure = validate_route_input(stops, vehicle, departure_text)
    G = load_graph()
    matrix, paths, all_stops = distance_matrix(G, stops)

    # Plan del optimizador (heurística)
    plan = optimize_plan(stops, vehicle, departure, matrix, all_stops)
    heuristic = {
        "km": sum(t["metrics"]["km"] for t in plan["trips"]),
        "min": sum(t["metrics"]["duration_min"] for t in plan["trips"]),
        "usd": sum(trip_cost(t["metrics"]) for t in plan["trips"]),
        "factible": plan["factible"],
    }

    # Solución exacta: probar todas las particiones y todos los órdenes
    capacity = VEHICLES[vehicle]["capacidad"]
    name_to_idx = {p["mercado"]: i for i, p in enumerate(all_stops) if i > 0}
    qty = {i: int(all_stops[i]["cajas"]) for i in name_to_idx.values()}
    indices = sorted(name_to_idx.values())

    mejor = None
    for particion in set_partitions(indices, capacity, qty):
        for orden_viajes in permutations(particion):
            # Simular cadena de viajes con el orden exacto
            clock = departure
            total_km = total_min = 0
            for viaje in orden_viajes:
                # Mejor orden de paradas para este viaje (fuerza bruta)
                mejor_orden = min(permutations(viaje),
                                  key=lambda o: sum(matrix[a, b]
                                                    for a, b in zip([0] + list(o), list(o) + [0])))
                metrics = route_metrics(list(mejor_orden),
                                        {p["mercado"]: int(p["cajas"]) for p in stops},
                                        matrix, all_stops, clock, vehicle)
                total_km += metrics["km"]
                total_min += metrics["duration_min"]
                clock = metrics["finish"]
            usd = total_km * COST_KM + total_min / 60 * COST_HOUR + len(orden_viajes) * FIXED_COST
            if mejor is None or total_min < mejor["min"]:
                mejor = {"km": total_km, "min": total_min, "usd": usd}

    # Calcular brecha
    gap_km = (heuristic["km"] - mejor["km"]) / mejor["km"] * 100 if mejor["km"] else 0
    gap_min = (heuristic["min"] - mejor["min"]) / mejor["min"] * 100 if mejor["min"] else 0
    gap_usd = (heuristic["usd"] - mejor["usd"]) / mejor["usd"] * 100 if mejor["usd"] else 0

    return {
        "heuristico": heuristic,
        "exacto": mejor,
        "gap_km_pct": round(gap_km, 2),
        "gap_min_pct": round(gap_min, 2),
        "gap_usd_pct": round(gap_usd, 2),
    }