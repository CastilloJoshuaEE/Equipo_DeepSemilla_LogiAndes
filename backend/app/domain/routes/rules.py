"""Reglas de negocio logístico: planta, flota, zonas, costos y umbrales."""


# Ubicacion de la planta LogiAndes (junto al Mercado Quito Sur).
PLANT = {
    "mercado": "Planta LogiAndes (junto al Mercado Quito Sur)",
    "lat": -0.260120,
    "lon": -78.531237,
}

# Flota disponible. Las placas coinciden con la Politica de Despacho,
# seccion 3 (esto lo verifica test_placa_coincide_con_politica).
VEHICLES = {
    "LA-01": {"capacidad": 200, "placa": "PBA-1234"},
    "LA-02": {"capacidad": 200, "placa": "PBC-5671"},
    "LA-03": {"capacidad": 120, "placa": "PBD-9088"},
}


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
