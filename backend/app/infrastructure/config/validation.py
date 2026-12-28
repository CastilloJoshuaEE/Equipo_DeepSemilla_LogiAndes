"""Comprobaciones de archivos al arrancar (faltantes, vacíos, ilegibles, punteros LFS)."""
from app.domain.locations.fiches import parse_fiches_text
from app.domain.normative.sections import split_policy_sections


def _read_head(path) -> bytes:
    with path.open("rb") as f:
        head = f.read(4096)
    if not head:
        raise ValueError("el archivo está vacío")
    if head.startswith(b"version https://git-lfs"):
        raise ValueError("es un puntero de Git LFS, no el archivo real")
    return head


def validate_data(cfg) -> dict:
    """Devuelve `{ok, errors, warnings}`; no lanza excepciones."""
    errors, warnings = [], []

    def check(label, path, extra=None):
        try:
            head = _read_head(path)
            if extra:
                extra(path, head)
        except (OSError, ValueError, UnicodeError) as exc:
            errors.append(f"{label} ({path.name}): {exc}")

    def graph(path, head):
        if b"<graphml" not in head:
            raise ValueError("no parece un GraphML")

    def places(path, head):
        if not parse_fiches_text(path.read_text(encoding="utf-8")):
            raise ValueError("no contiene fichas con ID, LATITUD y LONGITUD")

    def policy(path, head):
        if not split_policy_sections(path.read_text(encoding="utf-8"), path.name):
            raise ValueError("no contiene secciones numeradas")

    check("Grafo vial", cfg.graph_file, graph)
    check("Fichas de mercados", cfg.places_file, places)
    documents = sorted(cfg.knowledge_dir.glob("*.txt"))
    if not documents:
        errors.append("base_conocimiento/ no contiene documentos .txt")
    for document in documents:
        check("Normativa", document, policy)
    check("Imagen de ejemplo", cfg.image_file)
    try:
        for directory in (cfg.output_dir, cfg.registry_dir):
            directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        errors.append(f"No se puede escribir en el directorio de ejecución: {exc}")
    if not cfg.google_api_key:
        warnings.append("GOOGLE_API_KEY no configurada: chat, RAG y visión no funcionarán.")
    if not cfg.database_url:
        warnings.append("DATABASE_URL no configurada: registros y memoria se pierden al reiniciar "
                        "en un disco efímero (Render Free).")
    return {"ok": not errors, "errors": errors, "warnings": warnings}
