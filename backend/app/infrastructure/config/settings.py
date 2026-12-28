"""Configuración centralizada. Ninguna ruta depende del equipo del desarrollador.

- Originales (solo lectura, versionados): base_conocimiento/, datos_mapa/, imagenes/, data/.
- Generados y reconstruibles: RUNTIME_DIR (índice Chroma, mapas) y la caché del grafo.
- Críticos: registro de despachos y memoria (DATABASE_URL para conservarlos).
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[3]
# Las variables del sistema (Render) tienen prioridad sobre el archivo .env.
load_dotenv(BACKEND_DIR / ".env", override=False)


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


def _path(name: str, default: Path) -> Path:
    value = Path(_env(name, str(default)))
    return value if value.is_absolute() else BACKEND_DIR / value


@dataclass
class Settings:
    google_api_key: str = field(default_factory=lambda: _env("GOOGLE_API_KEY"), repr=False)
    llm_model: str = field(default_factory=lambda: _env("LLM_MODEL", "gemini-3.1-flash-lite"))
    embedding_model: str = field(default_factory=lambda: _env("EMBEDDING_MODEL", "gemini-embedding-2-preview"))
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL"), repr=False)
    access_key: str = field(default_factory=lambda: _env("APP_ACCESS_KEY"), repr=False)
    allowed_origins: list = field(default_factory=lambda: [
        o.strip().rstrip("/") for o in _env(
            "ALLOWED_ORIGINS", "http://localhost:8501,http://localhost:3000").split(",")
        if o.strip()])
    phoenix_url: str = field(default_factory=lambda: _env("PHOENIX_URL", "http://127.0.0.1:6006"))
    runtime_dir: Path = field(default_factory=lambda: _path("RUNTIME_DIR", BACKEND_DIR / "var"))
    knowledge_dir: Path = BACKEND_DIR / "base_conocimiento"
    map_data_dir: Path = BACKEND_DIR / "datos_mapa"
    image_file: Path = BACKEND_DIR / "imagenes" / "nota_pedido_san_roque.png"
    index_seed_dir: Path = BACKEND_DIR / "data" / "chroma_seed"
    graph_cache_file: Path = field(default_factory=lambda: _path(
        "GRAPH_CACHE_FILE", BACKEND_DIR / "data" / "generated" / "grafo_compacto.pkl"))

    @property
    def graph_file(self) -> Path:
        return self.map_data_dir / "grafo_logiandes_drive.graphml"

    @property
    def places_file(self) -> Path:
        return self.map_data_dir / "fichas_mercados_quito.txt"

    @property
    def chroma_dir(self) -> Path:
        return self.runtime_dir / "chroma"

    @property
    def output_dir(self) -> Path:
        return self.runtime_dir / "salidas"

    @property
    def registry_dir(self) -> Path:
        return self.runtime_dir / "registros"

    def require_api_key(self) -> str:
        if not self.google_api_key:
            raise RuntimeError("Falta GOOGLE_API_KEY. Configúrala como variable de entorno.")
        return self.google_api_key


settings = Settings()
