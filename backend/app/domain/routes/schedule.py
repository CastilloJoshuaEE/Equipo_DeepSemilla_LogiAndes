"""Zonas, tiempos, ventanas horarias, pico y placa y validación de paradas."""


import unicodedata
from datetime import datetime, timedelta

from .rules import URGENT_DEADLINE_HOUR, VEHICLES, ZONE_A, ZONE_B, ZONE_SPEED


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
