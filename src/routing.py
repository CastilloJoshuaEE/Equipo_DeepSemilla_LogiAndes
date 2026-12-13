"""Calculo de rutas CVRP sobre el grafo vial real de Quito.

Implementa el pipeline completo: carga del grafo GraphML, matriz de
distancias con Dijkstra, asignacion de viajes por capacidad, optimizacion
del orden de visita con ventanas horarias y generacion del mapa Folium.
"""

from itertools import permutations, combinations
from datetime import datetime, timedelta
from pathlib import Path
import json
import unicodedata

import networkx as nx
import osmnx as ox
import folium
from langchain_core.tools import tool

from .config import GRAPH_FILE, OUTPUT_DIR, PLANT, VEHICLES

# Zonas de circulacion segun el Reglamento, seccion 3.
ZONE_A = {"central", "san roque", "san francisco", "santa clara", "arenas"}
ZONE_B = {"inaquito", "la floresta", "america", "vicentina"}
ZONE_SPEED = {"A": 12.0, "B": 20.0, "C": 35.0}

# Costos de operacion segun la Politica de Despacho, seccion 7.
FIXED_COST = 12.0
COST_KM = 0.85
COST_HOUR = 6.50
MAX_TRIP_HOURS = 4.0
MAX_SHIFT_HOURS = 8.0

# Hora limite por defecto para pedidos urgentes (se puede ajustar por parada).
URGENT_DEADLINE_HOUR = 8

# Umbrales para decidir entre optimizacion exacta y heuristica.
MAX_PERMUTATION_STOPS = 6
MAX_PARTITION_STOPS = 6

_GRAPH = None


def load_graph():
    """Carga el grafo vial desde el archivo GraphML (con cache global).

    Returns:
        El grafo de NetworkX cargado desde `GRAPH_FILE`.

    Raises:
        FileNotFoundError: Si el archivo del grafo no existe.
    """
    global _GRAPH
    if _GRAPH is None:
        if not GRAPH_FILE.exists():
            raise FileNotFoundError(f"No existe el grafo vial: {GRAPH_FILE}")
        _GRAPH = ox.load_graphml(GRAPH_FILE)
    return _GRAPH


def _normalizar_zona(nombre: str) -> str:
    """Normaliza un nombre de mercado para compararlo con ZONE_A y ZONE_B.

    Pasa a minusculas y quita tildes y diacriticos. Asi "Iñaquito",
    "Inaquito" e "INAQUITO" se comparan igual, y lo mismo con "América"
    y "America".

    Args:
        nombre: Nombre del mercado tal como aparece en las fichas.

    Returns:
        El nombre en minusculas, sin tildes y con la enie reemplazada por
        una n simple para que coincida con los conjuntos de zonas.
    """
    n = nombre.strip().lower()
    # Reemplazar la enie por n (Iñaquito -> inaquito)
    n = n.replace("ñ", "n")
    # Quitar tildes y diacriticos (América -> america)
    n = unicodedata.normalize("NFKD", n)
    n = "".join(c for c in n if not unicodedata.combining(c))
    return n


def zone_for(name: str) -> str:
    """Devuelve la zona (A, B o C) de un mercado.

    Normaliza el nombre antes de compararlo con ZONE_A y ZONE_B, para que
    funcione con nombres como "Iñaquito", "Inaquito", "América" o "America".

    Args:
        name: Nombre del mercado.

    Returns:
        'A', 'B' o 'C' segun el Reglamento, seccion 3.
    """
    n = _normalizar_zona(name)
    if n in ZONE_A:
        return "A"
    if n in ZONE_B:
        return "B"
    return "C"


def nearest_node(G, lat: float, lon: float):
    """Devuelve el nodo del grafo mas cercano a una coordenada.

    Args:
        G: Grafo de NetworkX.
        lat: Latitud del punto.
        lon: Longitud del punto.

    Returns:
        El identificador del nodo mas cercano.
    """
    return ox.distance.nearest_nodes(G, X=float(lon), Y=float(lat))


def distance_matrix(G, stops: list):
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
    all_stops = [PLANT] + stops
    nodes = [nearest_node(G, p["lat"], p["lon"]) for p in all_stops]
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


def estimate_leg_minutes(km: float, from_place: dict, to_place: dict,
                         departure: datetime) -> float:
    """Estima los minutos de circulacion entre dos puntos.

    Usa la velocidad de planificacion de la zona de destino. En zona B
    durante horas pico baja a 12 km/h (Reglamento, seccion 6).

    Args:
        km: Distancia en kilometros.
        from_place: Parada de origen (no se usa en el calculo actual).
        to_place: Parada de destino.
        departure: Fecha y hora de salida del tramo.

    Returns:
        Minutos estimados de circulacion.
    """
    zone = zone_for(to_place["mercado"])
    speed = ZONE_SPEED[zone]
    if zone == "B" and ((7 <= departure.hour < 9) or
                        (17 <= departure.hour < 19)):
        speed = 12.0
    return km / speed * 60.0


def unload_minutes(boxes: int) -> float:
    """Calcula los minutos de descarga de una parada.

    Formula de la Politica de Despacho, seccion 6: 15 minutos fijos mas
    1 minuto por cada 10 cajas.

    Args:
        boxes: Cantidad de cajas a descargar.

    Returns:
        Minutos de descarga.
    """
    return 15.0 + boxes / 10.0


def arrival_allowed(place: dict, arrival: datetime, vehicle: str,
                    boxes: int) -> bool:
    """Comprueba si una parada se puede atender a la hora de llegada.

    Evalua las restricciones de Zona A, Zona B y pico y placa de la
    Politica y el Reglamento.

    Args:
        place: Parada con `mercado`.
        arrival: Fecha y hora de llegada.
        vehicle: Identificador del camion.
        boxes: Cantidad de cajas a descargar.

    Returns:
        True si la parada se puede atender, False si no.
    """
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
    restricted = {0: {"1", "2"}, 1: {"3", "4"}, 2: {"5", "6"},
                  3: {"7", "8"}, 4: {"9", "0"}}
    if zone in {"A", "B"} and weekday <= 4 and v["placa"][-1] in restricted[weekday]:
        if (hour < 9.5 and end_hour > 6) or (hour < 20 and end_hour > 16):
            allowed = False
    return allowed


def route_metrics(order: list, boxes_by_name: dict, matrix: dict,
                  all_stops: list, departure: datetime,
                  vehicle: str) -> dict:
    """Simula un viaje completo y devuelve sus metricas.

    Args:
        order: Lista de indices de paradas en orden de visita.
        boxes_by_name: Diccionario mercado -> cajas.
        matrix: Matriz de distancias entre paradas.
        all_stops: Lista de paradas (incluye la planta al inicio).
        departure: Fecha y hora de salida del viaje.
        vehicle: Identificador del camion.

    Returns:
        Diccionario con `km`, `drive_min`, `unload_min`, `waiting_min`,
        `duration_min`, `finish`, `arrivals` y `window_violations`.
    """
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

        wait = 0
        qty = boxes_by_name[destination["mercado"]]
        while not arrival_allowed(destination, clock, vehicle, qty) and wait < 24 * 60:
            clock += timedelta(minutes=1)
            wait += 1
        waiting_min += wait
        window_ok = arrival_allowed(destination, clock, vehicle, qty)
        if not window_ok:
            window_violations += 1
        arrivals.append({
            "mercado": destination["mercado"],
            "llegada": clock,
            "zona": zone_for(destination["mercado"]),
            "espera_min": wait,
            "ventana_ok": window_ok,
        })
        unload = unload_minutes(qty)
        unload_min += unload
        clock += timedelta(minutes=unload)
        current = idx

    km = matrix[current, 0]
    km_total += km
    drive = estimate_leg_minutes(km, all_stops[current], all_stops[0], clock)
    drive_min += drive
    clock += timedelta(minutes=drive)
    return {
        "km": km_total, "drive_min": drive_min,
        "unload_min": unload_min, "waiting_min": waiting_min,
        "duration_min": drive_min + unload_min + waiting_min,
        "finish": clock, "arrivals": arrivals,
        "window_violations": window_violations,
    }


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


def validate_route_input(stops: list, vehicle: str, departure_text: str):
    """Valida tipos y formatos de entrada antes de calcular la ruta.

    Args:
        stops: Lista de paradas.
        vehicle: Identificador del camion.
        departure_text: Fecha y hora en formato AAAA-MM-DD HH:MM.

    Returns:
        Una tupla `(VEHICLES[vehicle], departure)` con el camion y la
        fecha parseada.

    Raises:
        ValueError: Si algun campo falta o tiene formato incorrecto.
            El mensaje esta en espanol claro, sin texto crudo de Python.
    """
    errores = []
    if vehicle not in VEHICLES:
        errores.append(f"camion '{vehicle}' no reconocido. Use uno de {sorted(VEHICLES)}")
    if not stops:
        errores.append("la lista de paradas esta vacia")
    try:
        departure = datetime.strptime(departure_text, "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        errores.append(f"fecha_hora_salida '{departure_text}' invalida. Use AAAA-MM-DD HH:MM")
        departure = None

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
            try:
                p["cajas"] = int(cajas)
                cajas = p["cajas"]
            except ValueError:
                errores.append(
                    f"cajas de {nombre} debe ser un numero entero, "
                    f"recibido '{cajas}'"
                )
                continue
        if not (isinstance(cajas, int) and not isinstance(cajas, bool) and cajas > 0):
            errores.append(f"cantidad invalida para {nombre}: {cajas}")

    if errores:
        raise ValueError("No se puede calcular la ruta: " + "; ".join(errores))
    return VEHICLES[vehicle], departure


def check_restrictions(vehicle: str, departure: datetime, stops: list) -> list:
    """Evalua pico y placa en la hora de salida y devuelve advertencias.

    Args:
        vehicle: Identificador del camion.
        departure: Fecha y hora de salida.
        stops: Lista de paradas.

    Returns:
        Lista de advertencias (strings) sobre pico y placa.
    """
    v = VEHICLES[vehicle]
    warnings = []
    weekday = departure.weekday()
    plate_end = v["placa"][-1]
    restricted = {0: {"1", "2"}, 1: {"3", "4"}, 2: {"5", "6"},
                  3: {"7", "8"}, 4: {"9", "0"}}
    if weekday > 4:
        return warnings

    def en_pico(hora_decimal):
        return (6.0 <= hora_decimal < 9.5) or (16.0 <= hora_decimal < 20.0)

    salida_decimal = departure.hour + departure.minute / 60
    if plate_end in restricted[weekday] and en_pico(salida_decimal):
        if any(zone_for(p["mercado"]) in {"A", "B"} for p in stops):
            warnings.append(
                f"PICO Y PLACA: {vehicle} ({v['placa']}) sale a las "
                f"{departure.strftime('%H:%M')} con placa restringida en zonas A/B."
            )
    if plate_end in restricted[weekday]:
        warnings.append(
            f"PLACA RESTRINGIDA HOY ({vehicle} = {v['placa']}, termina en "
            f"{plate_end}): no puede circular en zonas A/B entre 06:00-09:30 "
            f"y 16:00-20:00. Verificar que ninguna llegada caiga en ese horario."
        )
    return warnings


def sugerir_camiones_alternativos(stops: list, departure: datetime,
                                   matrix: dict, all_stops: list,
                                   camion_original: str) -> list:
    """Evalua los otros camiones y devuelve los viables ordenados por costo.

    Args:
        stops: Lista de paradas.
        departure: Fecha y hora de salida.
        matrix: Matriz de distancias.
        all_stops: Lista de paradas con la planta al inicio.
        camion_original: Camion que no se debe evaluar.

    Returns:
        Lista de diccionarios con `camion`, `placa`, `viajes`, `minutos`
        y `costo_usd`, ordenados de menor a mayor costo.
    """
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
def make_map(trips, route_details, filename=None):
    """Genera dos versiones del mapa con nombres unicos.

    - ``mapa_despacho_<sufijo>.html``: sin teselas, con el grafo local
      como fondo. Se usa para descargar, porque no depende de internet ni
      del servidor de teselas de OpenStreetMap y evita el bloqueo HTTP 403.
    - ``mapa_despacho_osm_<sufijo>.html``: con teselas de OpenStreetMap.
      Se usa para mostrar el mapa en la interfaz cuando hay internet.

    El sufijo se genera con ``uuid4().hex[:8]`` para que cada llamada cree
    archivos nuevos y no sobrescriba los mapas de planificaciones anteriores.

    Args:
        trips: Lista de viajes (cada uno una lista de paradas).
        route_details: Lista de detalles con ``ordered_stops`` y ``node_path``.
        filename: Nombre base opcional. Si es None, se usa
            ``mapa_despacho_<sufijo>.html``. Si se pasa un nombre, se le
            inserta el sufijo antes de la extension.

    Returns:
        Tupla ``(osm_path, local_path)`` con las rutas absolutas de los dos
        archivos HTML, o ``(None, None)`` si no se pudo generar ninguno.
    """
    import uuid

    OUTPUT_DIR.mkdir(exist_ok=True, parents=True)

    try:
        G = load_graph()
    except Exception as exc:
        print(f"[make_map] No se pudo cargar el grafo: {exc}")
        return None, None

    # Sufijo unico para esta planificacion. Asi no se sobrescriben los
    # mapas de planificaciones anteriores.
    sufijo = uuid.uuid4().hex[:8]
    if filename is None:
        base_local = f"mapa_despacho_{sufijo}.html"
        base_osm = f"mapa_despacho_osm_{sufijo}.html"
    else:
        # Insertar el sufijo antes de la extension .html
        stem = filename[:-5] if filename.lower().endswith(".html") else filename
        base_local = f"{stem}_{sufijo}.html"
        base_osm = f"{stem}_osm_{sufijo}.html"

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

    center = [(min_lat + max_lat) / 2, (min_lon + max_lon) / 2]
    bounds = (min_lat, min_lon, max_lat, max_lon)

    osm_path = None
    local_path = None

    # -------------------------------------------------------------------
    # Intento 1: mapa con tiles de OpenStreetMap (para mostrar en la app)
    # -------------------------------------------------------------------
    try:
        m = folium.Map(
            location=center,
            zoom_start=13,
            tiles="OpenStreetMap",
            control_scale=True,
            prefer_canvas=True,
        )
        _add_routes_and_markers(m, G, trips, route_details, bounds, mode="osm")
        osm_path = OUTPUT_DIR / base_osm
        m.save(str(osm_path))
        print(f"[make_map] Mapa con OpenStreetMap generado: {osm_path}")
    except Exception as exc:
        print(f"[make_map] Fallo el mapa con OpenStreetMap: {exc}")

    # -------------------------------------------------------------------
    # Intento 2: mapa sin tiles, con el grafo local como fondo
    # (este es el que se descarga, no depende de internet ni de OSM)
    # -------------------------------------------------------------------
    try:
        m = folium.Map(
            location=center,
            zoom_start=13,
            tiles=None,
            control_scale=True,
            prefer_canvas=True,
        )
        _add_routes_and_markers(m, G, trips, route_details, bounds, mode="local")
        local_path = OUTPUT_DIR / base_local
        m.save(str(local_path))
        print(f"[make_map] Mapa con grafo local generado: {local_path}")
    except Exception as exc:
        print(f"[make_map] Fallo el mapa con grafo local: {exc}")

    # Devolver ambas rutas (pueden ser None si la version correspondiente fallo)
    return (
        str(osm_path) if osm_path and osm_path.exists() else None,
        str(local_path) if local_path and local_path.exists() else None,
    )
def _add_routes_and_markers(m, G, trips, route_details, bounds, mode="osm"):
    """Agrega al mapa las rutas, los marcadores y la atribucion.

    Args:
        m: Mapa de Folium.
        G: Grafo de NetworkX.
        trips: Lista de viajes.
        route_details: Lista de detalles con ``ordered_stops`` y ``node_path``.
        bounds: Tupla ``(min_lat, min_lon, max_lat, max_lon)`` con los
            limites del area del recorrido.
        mode: ``"osm"`` si el fondo son teselas de OSM, ``"local"`` si es
            el grafo local. Cambia el estilo de las calles y la atribucion.
    """
    min_lat, min_lon, max_lat, max_lon = bounds
    palette = ["blue", "green", "purple", "orange", "red"]

    # Si es modo local, dibujar las calles del grafo como fondo.
    if mode == "local":
        nodes_in_view = {
            node for node, data in G.nodes(data=True)
            if min_lat <= float(data.get("y", 999)) <= max_lat
            and min_lon <= float(data.get("x", 999)) <= max_lon
        }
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

    # Marcador de la planta.
    folium.Marker(
        [PLANT["lat"], PLANT["lon"]],
        tooltip="Planta LogiAndes",
        popup="Inicio y fin de los viajes",
        icon=folium.Icon(color="black", icon="industry", prefix="fa"),
    ).add_to(m)

    # Un color por camion (mismo esquema que el modo multi-camion).
    colores_camion = {
        "LA-01": "blue",
        "LA-02": "green",
        "LA-03": "purple",
        "LA-04": "orange",
        "LA-05": "red",
    }

    # Rutas y marcadores de cada viaje.
    for t_index, (trip, detail) in enumerate(zip(trips, route_details)):
        camion = detail.get("camion", "?")
        # Mismo color por camion que en el modo multi-camion. Si no hay
        # camion en el detalle, se cae a la paleta por viaje.
        if camion in colores_camion:
            color = colores_camion[camion]
        else:
            color = palette[t_index % len(palette)]
        coords = [
            (float(G.nodes[node]["y"]), float(G.nodes[node]["x"]))
            for node in detail["node_path"]
        ]
        folium.PolyLine(
            coords, color=color, weight=5, opacity=0.9,
            tooltip=f"{camion} - Viaje {t_index + 1}",
        ).add_to(m)
        for pos, place in enumerate(detail["ordered_stops"], start=1):
            # Etiqueta "camion-posicion": "01-1", "02-1", ...
            etiqueta = f"{camion.split('-')[-1]}-{pos}"
            folium.Marker(
                [place["lat"], place["lon"]],
                tooltip=f"{camion} - PARADA: {place['mercado'].upper()}",
                popup=f"{camion}<br>{place['mercado']}<br>Cajas: {place['cajas']}",
                icon=folium.DivIcon(html=(
                    f'<div style="background:{color};color:white;border-radius:50%;'
                    f'width:32px;height:32px;text-align:center;font-weight:bold;'
                    f'font-size:11px;line-height:32px">{etiqueta}</div>'
                )),
            ).add_to(m)

    # Atribucion.
    if mode == "osm":
        attribution_text = (
            'Teselas: '
            '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
            '&copy; OpenStreetMap contributors</a>'
        )
    else:
        attribution_text = (
            'Calles: '
            '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
            '&copy; OpenStreetMap contributors</a> &middot; Grafo local del proyecto'
        )
    attribution = folium.Element(
        f'<div style="position:fixed;bottom:8px;left:8px;z-index:9999;'
        f'background:rgba(255,255,255,.92);padding:4px 7px;border:1px solid #bbb;'
        f'font-size:11px">{attribution_text}</div>'
    )
    m.get_root().html.add_child(attribution)
    folium.LayerControl(collapsed=False).add_to(m)
    m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])

# ==========================================================================
# Optimizacion consciente de ventanas horarias (correccion E3)
# ==========================================================================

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

def calculate_dispatch(stops: list, vehicle: str, departure_text: str,
                       exact_compare: bool = True,
                       generar_mapa: bool = True) -> dict:
    """Calcula el plan completo de despacho para un camion.

    Args:
        stops: Lista de paradas con `mercado`, `lat`, `lon`, `cajas` y
            `urgente`.
        vehicle: Identificador del camion.
        departure_text: Fecha y hora en formato AAAA-MM-DD HH:MM.
        exact_compare: Si es True, incluye una comparacion heuristica vs.
            exacto para cada viaje. Por defecto True.
        generar_mapa: Si es True, genera el mapa individual del camion.
            Si es False, no genera archivos en disco y deja `mapa_html`
            y `mapa_osm_html` en None. Se usa False cuando el plan se
            calcula como parte de una operacion de varios camiones y el
            mapa se genera una sola vez al final con `make_map_multi`.
    Returns:
        Diccionario con el plan completo: `camion`, `placa`,
        `capacidad_por_viaje`, `demanda_total`, `numero_viajes`,
        `viajes`, `total_km`, `total_minutos`, `costo_total_usd`,
        `factible`, `metodo_optimizacion`, `alternativas`,
        `advertencias` y `mapa_html`.

    Raises:
        ValueError: Si la validacion de entrada falla.
    """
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
    if generar_mapa:
        try:
            osm_path, local_path = make_map(trips, route_details)
        except Exception as exc:
            print(f"[calculate_dispatch] No se pudo generar el mapa: {exc}")
            osm_path, local_path = None, None
    else:
        osm_path, local_path = None, None
    return {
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
        "mapa_html": local_path,        # version descargable (sin OSM)
        "mapa_osm_html": osm_path,      # version con OSM (para mostrar)
    }


@tool
def calcular_ruta_despacho(paradas: list[dict], camion: str,
                           fecha_hora_salida: str) -> str:
    """Calcula un despacho CVRP sobre el grafo real de Quito.

    Args:
        paradas: Lista de paradas con `mercado`, `lat`, `lon`, `cajas`
            y `urgente`.
        camion: Identificador del camion (LA-01, LA-02 o LA-03).
        fecha_hora_salida: Fecha y hora en formato AAAA-MM-DD HH:MM.

    Returns:
        Un string JSON con el plan completo o un mensaje de error de
        validacion en espanol.
    """
    try:
        result = calculate_dispatch(paradas, camion, fecha_hora_salida)
        return json.dumps(result, ensure_ascii=False, indent=2)
    except ValueError as exc:
        return f"ERROR DE VALIDACION: {exc}"
    except Exception as exc:
        return f"ERROR AL CALCULAR LA RUTA: {type(exc).__name__}: {exc}"


def comparar_con_exacto(stops: list, vehicle: str,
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
    G = load_graph()
    matrix, paths, all_stops = distance_matrix(G, stops)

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
def make_map_multi(trips_all, route_details_all, filename=None):
    """Genera un solo mapa con todas las rutas y un color por camion.

    Similar a ``make_map``, pero recibe ``route_details_all`` con el campo
    ``camion`` en cada detalle para colorear las rutas de forma diferenciada.

    Args:
        trips_all: Lista plana de viajes (todas las rutas de todos los camiones).
        route_details_all: Lista de detalles con ``ordered_stops``,
            ``node_path`` y ``camion``.
        filename: Nombre base opcional. Si es None, se genera un sufijo unico.

    Returns:
        Tupla ``(osm_path, local_path)`` con las rutas de los dos HTML.
    """
    import uuid

    OUTPUT_DIR.mkdir(exist_ok=True, parents=True)

    try:
        G = load_graph()
    except Exception as exc:
        print(f"[make_map_multi] No se pudo cargar el grafo: {exc}")
        return None, None

    sufijo = uuid.uuid4().hex[:8]
    if filename is None:
        base_local = f"mapa_despacho_{sufijo}.html"
        base_osm = f"mapa_despacho_osm_{sufijo}.html"
    else:
        stem = filename[:-5] if filename.lower().endswith(".html") else filename
        base_local = f"{stem}_{sufijo}.html"
        base_osm = f"{stem}_osm_{sufijo}.html"

    all_lat = [float(PLANT["lat"])]
    all_lon = [float(PLANT["lon"])]
    for detail in route_details_all:
        for node in detail["node_path"]:
            all_lat.append(float(G.nodes[node]["y"]))
            all_lon.append(float(G.nodes[node]["x"]))
        for place in detail["ordered_stops"]:
            all_lat.append(float(place["lat"]))
            all_lon.append(float(place["lon"]))

    lat_span = max(all_lat) - min(all_lat) if all_lat else 0
    lon_span = max(all_lon) - min(all_lon) if all_lon else 0
    pad_lat = max(0.004, lat_span * 0.08)
    pad_lon = max(0.004, lon_span * 0.08)
    min_lat, max_lat = min(all_lat) - pad_lat, max(all_lat) + pad_lat
    min_lon, max_lon = min(all_lon) - pad_lon, max(all_lon) + pad_lon
    center = [(min_lat + max_lat) / 2, (min_lon + max_lon) / 2]
    bounds = (min_lat, min_lon, max_lat, max_lon)

    osm_path = None
    local_path = None

    try:
        m = folium.Map(location=center, zoom_start=13, tiles="OpenStreetMap",
                       control_scale=True, prefer_canvas=True)
        _add_routes_and_markers_multi(m, G, route_details_all, bounds, mode="osm")
        osm_path = OUTPUT_DIR / base_osm
        m.save(str(osm_path))
        print(f"[make_map_multi] Mapa con OpenStreetMap generado: {osm_path}")
    except Exception as exc:
        print(f"[make_map_multi] Fallo el mapa con OpenStreetMap: {exc}")

    try:
        m = folium.Map(location=center, zoom_start=13, tiles=None,
                       control_scale=True, prefer_canvas=True)
        _add_routes_and_markers_multi(m, G, route_details_all, bounds, mode="local")
        local_path = OUTPUT_DIR / base_local
        m.save(str(local_path))
        print(f"[make_map_multi] Mapa con grafo local generado: {local_path}")
    except Exception as exc:
        print(f"[make_map_multi] Fallo el mapa con grafo local: {exc}")

    return (
        str(osm_path) if osm_path and osm_path.exists() else None,
        str(local_path) if local_path and local_path.exists() else None,
    )


def _add_routes_and_markers_multi(m, G, route_details_all, bounds, mode="osm"):
    """Agrega al mapa todas las rutas con un color por camion."""
    min_lat, min_lon, max_lat, max_lon = bounds
    # Un color por camion (se asignan en orden de aparicion)
    colores_camion = {
        "LA-01": "blue",
        "LA-02": "green",
        "LA-03": "purple",
        "LA-04": "orange",
        "LA-05": "red",
    }

    # Fondo del grafo local si aplica
    if mode == "local":
        nodes_in_view = {
            node for node, data in G.nodes(data=True)
            if min_lat <= float(data.get("y", 999)) <= max_lat
            and min_lon <= float(data.get("x", 999)) <= max_lon
        }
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

    # Marcador de la planta
    folium.Marker(
        [PLANT["lat"], PLANT["lon"]],
        tooltip="Planta LogiAndes",
        popup="Inicio y fin de los viajes",
        icon=folium.Icon(color="black", icon="industry", prefix="fa"),
    ).add_to(m)

    # Una capa por camion, con color propio
    for detail in route_details_all:
        camion = detail.get("camion", "?")
        color = colores_camion.get(camion, "gray")
        coords = [
            (float(G.nodes[node]["y"]), float(G.nodes[node]["x"]))
            for node in detail["node_path"]
        ]
        folium.PolyLine(
            coords, color=color, weight=5, opacity=0.9,
            tooltip=f"{camion}",
        ).add_to(m)
        # Numeracion unica por camion: el marcador muestra el numero de
        # parada dentro del camion y el identificador del camion, por
        # ejemplo "LA-01-1", "LA-01-2", "LA-02-1". 
        for pos, place in enumerate(detail["ordered_stops"], start=1):
            etiqueta = f"{camion.split('-')[-1]}-{pos}"  # ej. "01-1", "02-1"
            folium.Marker(
                [place["lat"], place["lon"]],
                tooltip=f"{camion} - Parada: {place['mercado']}",
                popup=f"{camion}<br>{place['mercado']}<br>Cajas: {place['cajas']}",
                icon=folium.DivIcon(html=(
                    f'<div style="background:{color};color:white;border-radius:50%;'
                    f'width:32px;height:32px;text-align:center;font-weight:bold;'
                    f'font-size:11px;line-height:32px">{etiqueta}</div>'
                )),
            ).add_to(m)

    if mode == "osm":
        attribution_text = (
            'Teselas: '
            '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
            '&copy; OpenStreetMap contributors</a>'
        )
    else:
        attribution_text = (
            'Calles: '
            '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
            '&copy; OpenStreetMap contributors</a> &middot; Grafo local del proyecto'
        )
    attribution = folium.Element(
        f'<div style="position:fixed;bottom:8px;left:8px;z-index:9999;'
        f'background:rgba(255,255,255,.92);padding:4px 7px;border:1px solid #bbb;'
        f'font-size:11px">{attribution_text}</div>'
    )
    m.get_root().html.add_child(attribution)
    folium.LayerControl(collapsed=False).add_to(m)
    m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])
    
def calculate_multiple_dispatches(camiones: list, departure_text: str) -> dict:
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
            plan = calculate_dispatch(paradas, camion, departure_text,
                                      exact_compare=False,
                                      generar_mapa=False)
        except ValueError as exc:
            advertencias.append(f"{camion}: {exc}")
            continue
        # Quitar las rutas de mapa del plan individual; el mapa se genera
        # una sola vez al final con todas las rutas juntas.
        plan.pop("mapa_html", None)
        plan.pop("mapa_osm_html", None)
        planes.append(plan)
        total_km += plan.get("total_km", 0)
        total_min += plan.get("total_minutos", 0)
        total_cost += plan.get("costo_total_usd", 0)
        advertencias.extend(plan.get("advertencias", []))

        # Reconstruir los trips y route_details para el mapa unico.
        # calculate_dispatch no expone estos objetos, asi que se recalculan
        # a partir del plan y de la matriz de distancias.
        try:
            G = load_graph()
            matrix, paths, all_stops = distance_matrix(G, paradas)
            # Recalcular el plan optimizado para obtener trips y paths
            from datetime import datetime
            departure = datetime.strptime(departure_text, "%Y-%m-%d %H:%M")
            plan_int = optimize_plan(paradas, camion, departure, matrix, all_stops)
            for t in plan_int["trips"]:
                order = t["order"]
                ordered_stops = [all_stops[i] for i in order]
                full_path = []
                chain = [0] + order + [0]
                for a, b in zip(chain, chain[1:]):
                    segment = paths[a, b]
                    full_path.extend(segment if not full_path else segment[1:])
                trips_all.append([all_stops[i] for i in order])
                route_details_all.append({
                    "ordered_stops": ordered_stops,
                    "node_path": full_path,
                    "camion": camion,
                })
        except Exception as exc:
            advertencias.append(f"{camion}: no se pudo reconstruir la ruta para el mapa: {exc}")

    if not planes:
        raise ValueError("Ningun camion pudo calcularse. " + " ".join(advertencias))

    # Generar un solo mapa con todas las rutas juntas.
    try:
        osm_path, local_path = make_map_multi(trips_all, route_details_all)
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