"""Experimentos reproducibles de top_k para la colección de normativa."""
from src.knowledge import retrieve_policy

CONSULTAS = [
    "¿Cuánto cuesta la multa por detenerse en doble fila en la avenida Amazonas?",
    "¿Cuál es el precio de la leche?",
    "¿En qué horario puede ingresar un camión mediano al Centro Histórico?",
]

def main():
    for query in CONSULTAS:
        print("\nCONSULTA:", query)
        for k in (2, 4, 6):
            print(f"\n top_k={k}")
            for doc, distance in retrieve_policy(query, top_k=k):
                print(f" distancia_coseno={distance:.4f} | "
                      f"{doc.metadata.get('source')} sección "
                      f"{doc.metadata.get('section')} – {doc.metadata.get('title')}")

if __name__ == "__main__":
    main()
