"""Experimentos reproducibles de top_k para la coleccion de normativa.

Distingue entre:
- Consultas VALIDAS (la respuesta esta en la base): se mide precision@k.
- Consultas FUERA DE LA BASE (la respuesta no esta): se mide si la
  distancia del top-1 supera el umbral sugerido a partir de las consultas
  validas.

Ejecutar con: python experimentos_rag.py
"""

from src.knowledge import retrieve_policy

# (consulta, sección esperada, descripción de la sección esperada)
CONSULTAS_VALIDAS = [
    ("¿Cuánto cuesta la multa por detenerse en doble fila en la avenida Amazonas?",
     "8", "Sanciones"),
    ("¿En qué horario puede ingresar un camión mediano al Centro Histórico?",
     "4", "Horarios permitidos de ingreso y descarga"),
    ("¿Qué pasa si un camión circula con placa restringida?",
     "5", "Restricción por placa"),
    ("¿Cuál es la velocidad de planificación en la Zona A?",
     "6", "Velocidades de planificación"),
]

# Consultas que NO deben tener respuesta en la base
CONSULTAS_FUERA = [
    "¿Cuál es el precio de la leche?",
    "¿Cuántos empleados tiene LogiAndes?",
    "¿Cuál es el horario de la cafetería?",
]


def main():
    print("=" * 95)
    print("EXPERIMENTO top_k — Precisión@k sobre la colección de normativa")
    print("=" * 95)

    # =====================================================================
    # PARTE 1: consultas VÁLIDAS (con sección esperada)
    # =====================================================================
    print("\nPARTE 1 — Consultas VÁLIDAS (la respuesta está en la base)")
    print("-" * 95)
    print(f"{'Consulta':<55} {'k':>2} {'Sec. esp.':>10} {'Sec. top-1':>10} {'OK':>4} {'Dist.':>8}")
    print("-" * 95)

    resumen = {2: {"aciertos": 0, "total": 0},
               4: {"aciertos": 0, "total": 0},
               6: {"aciertos": 0, "total": 0}}

    # Distancia máxima observada en consultas válidas (se llena en la Parte 1)
    dist_max_valida = 0.0

    for consulta, seccion_esperada, _ in CONSULTAS_VALIDAS:
        if seccion_esperada is None:
            continue
        for k in (2, 4, 6):
            resultados = retrieve_policy(consulta, top_k=k)
            if not resultados:
                continue
            doc_top1, dist_top1 = resultados[0]
            seccion_top1 = doc_top1.metadata.get("section", "?")
            secciones_recuperadas = {d.metadata.get("section") for d, _ in resultados}
            acierto = "SI" if seccion_esperada in secciones_recuperadas else "NO"
            if acierto == "SI":
                resumen[k]["aciertos"] += 1
            resumen[k]["total"] += 1
            # Actualizar la distancia máxima observada en consultas válidas
            if dist_top1 > dist_max_valida:
                dist_max_valida = dist_top1
            print(f"{consulta[:55]:<55} {k:>2} {seccion_esperada:>10} "
                  f"{seccion_top1:>10} {acierto:>4} {dist_top1:>8.4f}")

    print("\nRESUMEN — Precisión@k (solo consultas válidas)")
    for k in (2, 4, 6):
        a, t = resumen[k]["aciertos"], resumen[k]["total"]
        pct = (a / t * 100) if t else 0
        print(f"  k={k}: {a}/{t} consultas con la sección correcta ({pct:.0f}%)")

    print("\nDECISIÓN DE k:")
    if resumen[2]["aciertos"] == resumen[4]["aciertos"] == resumen[6]["aciertos"]:
        print("  Los tres valores de k dan la misma precisión. Se elige k=2")
        print("  porque reduce el contexto enviado al LLM (menor costo y latencia).")
    elif resumen[4]["aciertos"] > resumen[2]["aciertos"]:
        print("  k=4 mejora sobre k=2. Se elige k=4.")
    else:
        print("  k=6 aporta secciones nuevas. Se elige k=6.")

    # =====================================================================
    # PARTE 2: consultas FUERA DE LA BASE (no deben tener respuesta)
    #
    # En lugar de un umbral fijo (0.6), se usa la distancia máxima observada
    # en las consultas válidas + 0.05 de margen. Si la distancia del top-1
    # de una consulta fuera de la base supera ese umbral, se considera que
    # el retrieval está diciendo "no encontré nada relevante", que es lo
    # correcto. Si no lo supera, el retrieval trajo un chunk que se parece
    # demasiado a una consulta válida, y el sistema debería delegar la
    # decisión al LLM.
    # =====================================================================
    umbral_sugerido = dist_max_valida + 0.05
    print("\n" + "=" * 95)
    print("PARTE 2 — Consultas FUERA DE LA BASE (el sistema debe reconocer que no sabe)")
    print("=" * 95)
    print(f"Distancia máxima en consultas válidas: {dist_max_valida:.4f}")
    print(f"Umbral sugerido (máx + 0.05): {umbral_sugerido:.4f}\n")
    print(f"{'Consulta':<55} {'Sec. top-1':>10} {'Dist. top-1':>12} {'Aceptable':>10}")
    print("-" * 95)

    for consulta in CONSULTAS_FUERA:
        resultados = retrieve_policy(consulta, top_k=1)
        if not resultados:
            print(f"{consulta[:55]:<55} {'-':>10} {'-':>12} {'-':>10}")
            continue
        doc_top1, dist_top1 = resultados[0]
        seccion_top1 = doc_top1.metadata.get("section", "?")
        # Aceptable si la distancia supera el umbral sugerido
        aceptable = "SI" if dist_top1 > umbral_sugerido else "NO"
        print(f"{consulta[:55]:<55} {seccion_top1:>10} {dist_top1:>12.4f} {aceptable:>10}")

    print("\nLECTURA DE LA PARTE 2:")
    print(f"  - Si 'Aceptable' es SI: el retrieval distingue bien la consulta fuera de la base")
    print(f"    (distancia > {umbral_sugerido:.4f}). El umbral de answer_policy puede ser {umbral_sugerido:.4f}.")
    print(f"  - Si 'Aceptable' es NO: el retrieval trae un chunk que se parece demasiado a una")
    print(f"    consulta válida (distancia <= {umbral_sugerido:.4f}). El umbral de distancia NO es")
    print(f"    suficiente para este corpus; se delega la decisión final al LLM con MAX_DISTANCE=0.75.")


if __name__ == "__main__":
    main()