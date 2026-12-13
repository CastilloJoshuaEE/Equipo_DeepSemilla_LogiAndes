"""Comparación: heurística NN+2-opt vs tool vs exacto.

Uso:
    python comparar_heuristica.py
"""

from datetime import datetime

from src.routing import (
    load_graph,
    distance_matrix,
    nearest_neighbor_order,
    two_opt,
    exact_order,
    assign_trips,
    optimize_plan,
    trip_cost,
)
from src.config import VEHICLES


# ---------------------------------------------------------------------------
# Datos de prueba (mismos que la demo del agente)
# ---------------------------------------------------------------------------
STOPS = [
    {"mercado": "San Roque",   "lat": -0.2295, "lon": -78.5180, "cajas": 80,  "urgente": True},
    {"mercado": "Central",     "lat": -0.2205, "lon": -78.5125, "cajas": 120, "urgente": False},
    {"mercado": "Santa Clara", "lat": -0.1970, "lon": -78.4870, "cajas": 60,  "urgente": False},
    {"mercado": "Iñaquito",    "lat": -0.1760, "lon": -78.4830, "cajas": 90,  "urgente": False},
]
VEHICLE = "LA-02"
DEPARTURE = datetime(2026, 12, 15, 6, 0)   # martes 15/12/2026 06:00


def main():
    G = load_graph()
    matrix, _, all_stops = distance_matrix(G, STOPS)
    name_to_idx = {p["mercado"]: i for i, p in enumerate(all_stops) if i > 0}

    # -------------------------------------------------------------------
    # 1. Heurística NN + 2-opt (solo km, sin ventanas horarias)
    # -------------------------------------------------------------------
    trips = assign_trips(STOPS, VEHICLES[VEHICLE]["capacidad"])
    total_km_heur = 0.0
    detalle_heur = []
    for trip in trips:
        idxs = [name_to_idx[p["mercado"]] for p in trip]
        order = nearest_neighbor_order(idxs, matrix)
        order = two_opt(order, matrix)
        chain = [0] + order + [0]
        km = sum(matrix[a, b] for a, b in zip(chain, chain[1:]))
        total_km_heur += km
        detalle_heur.append({
            "mercados": [all_stops[i]["mercado"] for i in order],
            "km": round(km, 2),
        })

    # -------------------------------------------------------------------
    # 2. Exacto por viaje (mismo reparto, mejor orden por permutaciones)
    # -------------------------------------------------------------------
    total_km_exacto = 0.0
    detalle_exacto = []
    for trip in trips:
        idxs = [name_to_idx[p["mercado"]] for p in trip]
        _, km = exact_order(idxs, matrix)
        total_km_exacto += km
        detalle_exacto.append(round(km, 2))

    # -------------------------------------------------------------------
    # 3. Tool (optimize_plan): ventanas horarias + pico y placa + costo
    # -------------------------------------------------------------------
    plan = optimize_plan(STOPS, VEHICLE, DEPARTURE, matrix, all_stops)
    total_km_tool = sum(t["metrics"]["km"] for t in plan["trips"])
    total_min_tool = sum(t["metrics"]["duration_min"] for t in plan["trips"])
    total_usd_tool = sum(trip_cost(t["metrics"]) for t in plan["trips"])

    # -------------------------------------------------------------------
    # Reporte
    # -------------------------------------------------------------------
    print("=" * 72)
    print(f"Comparación heurística vs exacto vs tool — {VEHICLE} — {DEPARTURE}")
    print("=" * 72)

    print("\n[1] Heurística NN + 2-opt (solo km)")
    for i, d in enumerate(detalle_heur, 1):
        print(f"    Viaje {i}: {d['mercados']}  →  {d['km']:.2f} km")
    print(f"    TOTAL: {total_km_heur:.2f} km")

    print("\n[2] Exacto por viaje (mismo reparto)")
    for i, km in enumerate(detalle_exacto, 1):
        print(f"    Viaje {i}: {km:.2f} km")
    print(f"    TOTAL: {total_km_exacto:.2f} km")

    print("\n[3] Tool (optimize_plan: ventanas + pico y placa + costo)")
    for i, t in enumerate(plan["trips"], 1):
        mercados = [all_stops[j]["mercado"] for j in t["order"]]
        print(f"    Viaje {i}: {mercados}  →  {t['metrics']['km']:.2f} km, "
              f"{t['metrics']['duration_min']:.0f} min")
    print(f"    TOTAL: {total_km_tool:.2f} km, {total_min_tool:.0f} min, "
          f"USD {total_usd_tool:.2f}")

    # -------------------------------------------------------------------
    # Gaps
    # -------------------------------------------------------------------
    print("\n" + "-" * 72)
    print(f"{'Método':<35}{'km':>10}{'gap vs exacto':>18}")
    print("-" * 72)
    for nombre, km in [("Exacto (fuerza bruta)", total_km_exacto),
                       ("Heurística NN + 2-opt", total_km_heur),
                       ("Tool (optimize_plan)", total_km_tool)]:
        gap = (km - total_km_exacto) / total_km_exacto * 100 if total_km_exacto else 0
        print(f"{nombre:<35}{km:>10.2f}{gap:>+17.2f} %")
    print("-" * 72)
    print("\nNota: la tool puede superar al exacto en km porque respeta")
    print("ventanas horarias (Zona A 05:00-09:00 y 20:00-22:00), pico y")
    print("placa y cadena de frío; el exacto solo minimiza km.")


if __name__ == "__main__":
    main()