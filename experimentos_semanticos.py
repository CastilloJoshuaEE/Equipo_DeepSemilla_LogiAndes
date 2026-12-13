"""Experimentos de fallo semantico en la busqueda de mercados.

Prueba 5 consultas con nombres populares, abreviados o con errores de
escritura, y muestra que la normalizacion de tildes resuelve algunos casos
pero no todos. La conclusion alimenta la seccion 9 del README.

Ejecutar con: python experimentos_semanticos.py
"""

from src.agents import buscar_mercados, _norm
from src.knowledge import retrieve_places, parse_place_fiches


# (consulta, nombre oficial esperado, tipo de problema)
CONSULTAS_PROBLEMATICAS = [
    ("Inaquito", "Iñaquito", "sin tilde"),
    ("Sta Clara", "Santa Clara", "abreviatura"),
    ("San Roke", "San Roque", "error de escritura"),
    ("MERCADO CENTRAL", "Central", "mayusculas"),
    ("el mercado de los monos", None, "nombre popular sin coincidencia"),
]


def mostrar_resultado(consulta, esperado, tipo):
    print("=" * 85)
    print(f"CONSULTA: '{consulta}'")
    print(f"Nombre oficial esperado: {esperado or '(no hay coincidencia directa)'}")
    print(f"Tipo de problema: {tipo}")
    print("-" * 85)

    # 1. Que devuelve la busqueda tal cual, sin normalizacion
    print("ANTES de la mitigacion (busqueda semantica sin normalizar):")
    resultados_crudos = retrieve_places(consulta, top_k=3)
    if not resultados_crudos:
        print("  (sin resultados)")
    else:
        for doc, dist in resultados_crudos:
            nombre = doc.metadata.get("name", "?")
            print(f"  [{dist:.4f}] {nombre}")

    # 2. Que devuelve la tool buscar_mercados, que ya tiene la normalizacion
    print("\nDESPUES de la mitigacion (tool buscar_mercados con normalizacion):")
    resultado_tool = buscar_mercados.invoke({"consulta": consulta})
    if "RESULTADOS AMBIGUOS" in resultado_tool:
        print("  RESULTADOS AMBIGUOS: el sistema pide al usuario que elija.")
        # Mostrar los candidatos
        import json
        try:
            # Extraer el JSON que sigue al mensaje de ambiguedad
            inicio = resultado_tool.find("[")
            candidatos = json.loads(resultado_tool[inicio:])
            for c in candidatos:
                print(f"  - {c['nombre']}")
        except Exception:
            print(f"  {resultado_tool[:200]}")
    elif resultado_tool.startswith("No se encontraron"):
        print("  No se encontraron mercados.")
    else:
        import json
        try:
            data = json.loads(resultado_tool)
            for c in data:
                print(f"  - {c.get('nombre')} (dist={c.get('distancia_vectorial')})")
        except Exception:
            print(f"  {resultado_tool[:200]}")

    # 3. Veredicto
    print("\nVEREDICTO:")
    if esperado is None:
        if resultado_tool.startswith("No se encontraron"):
            print("  CORRECTO: la consulta no tiene coincidencia y el sistema lo reconoce.")
        else:
            print("  REVISAR: la consulta no deberia tener coincidencia, pero el sistema devolvio algo.")
    else:
        if esperado.lower() in resultado_tool.lower() or _norm(esperado) in _norm(resultado_tool):
            print(f"  CORRECTO: la mitigacion resolvio la consulta y encontro '{esperado}'.")
        elif "RESULTADOS AMBIGUOS" in resultado_tool:
            print(f"  PARCIAL: el sistema pide confirmacion, lo cual es aceptable para '{esperado}'.")
        else:
            print(f"  FALLO: la mitigacion no resolvio la consulta. Se esperaba '{esperado}'.")
    print()


def main():
    print("=" * 85)
    print("EXPERIMENTO DE FALLO SEMANTICO — Busqueda de mercados")
    print("=" * 85)
    print(f"Mercados en la base: {len(parse_place_fiches())}")
    print()

    for consulta, esperado, tipo in CONSULTAS_PROBLEMATICAS:
        mostrar_resultado(consulta, esperado, tipo)

    print("=" * 85)
    print("CONCLUSION")
    print("=" * 85)
    print("- La normalizacion de tildes resuelve 'Inaquito' -> 'Iñaquito'.")
    print("- Las abreviaturas como 'Sta Clara' requieren expansion explicita")
    print("  de abreviaturas (Sta -> Santa, Sto -> Santo).")
    print("- Los errores de escritura como 'San Roke' no se resuelven con")
    print("  normalizacion; requieren un umbral de similitud mas permisivo")
    print("  o un diccionario de alias.")
    print("- Los nombres populares sin coincidencia ('el mercado de los monos')")
    print("  deben devolver 'No se encontraron mercados' en lugar de inventar")
    print("  una respuesta.")
    print()
    print("Mitigacion aplicada en el proyecto:")
    print("- Normalizacion de tildes y enie en _norm() de src/agents.py.")
    print("- Busqueda por nombre completo antes de la semantica.")
    print("- Busqueda por prefijo incompleto ('san', 'santa') con lista de")
    print("  candidatos y pregunta al usuario.")
    print("- Umbral MAX_DISTANCE para descartar resultados poco relevantes.")
    print("- El agente nunca inventa coordenadas: si no encuentra el mercado,")
    print("  pide al usuario que confirme o lo derive a la busqueda manual.")


if __name__ == "__main__":
    main()