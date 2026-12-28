"""Paso de build: valida los datos, genera la caché del grafo y prepara el índice.

Solo genera embeddings si los documentos cambiaron respecto a la semilla.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.container import Container  # noqa: E402
from app.infrastructure.config.validation import validate_data  # noqa: E402


def main() -> int:
    container = Container()
    report = validate_data(container.cfg)
    for line in report["errors"] + report["warnings"]:
        print(line)
    if not report["ok"]:
        return 1
    graph = container.network.load()
    print(f"Grafo listo: {graph.number_of_nodes()} nodos, {graph.number_of_edges()} aristas")
    store = container.vector_store
    store.seed()
    saved = container.cfg.chroma_dir / "huella.txt"
    if saved.exists() and saved.read_text().strip() == store.fingerprint():
        print("Índice Chroma al día: no se generan embeddings.")
    elif container.cfg.google_api_key:
        try:
            print("Documentos modificados; índice reconstruido:", store.build())
        except Exception as exc:  # el build no debe fallar por cuota o red
            print(f"No se pudo indexar ahora ({type(exc).__name__}); se hará al primer uso.")
    else:
        print("Índice desactualizado; se generará al primer uso.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
