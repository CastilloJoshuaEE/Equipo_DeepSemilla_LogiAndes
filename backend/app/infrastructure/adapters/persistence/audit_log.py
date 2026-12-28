"""Registro de despachos: archivo JSON por línea (local) o PostgreSQL (duradero)."""
import json
import threading
from pathlib import Path


class JsonlAuditLog:
    """Formato original: `registro_despachos.txt`, un JSON por línea."""

    def __init__(self, directory: Path):
        self.file = directory / "registro_despachos.txt"
        self._lock = threading.Lock()

    def append(self, record: dict) -> str:
        with self._lock:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            with self.file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return str(self.file)


class PostgresAuditLog:
    """Mismo registro en una columna JSONB (Neon u otro PostgreSQL)."""

    def __init__(self, url: str):
        self.url, self._ready = url, False

    def append(self, record: dict) -> str:
        import psycopg

        # Conexión corta: permite que la base se suspenda cuando no hay uso.
        with psycopg.connect(self.url, connect_timeout=15) as conn:
            if not self._ready:
                conn.execute("CREATE TABLE IF NOT EXISTS registro_despachos ("
                             "id BIGSERIAL PRIMARY KEY, creado TIMESTAMPTZ NOT NULL DEFAULT now(), "
                             "datos JSONB NOT NULL)")
            conn.execute("INSERT INTO registro_despachos (datos) VALUES (%s::jsonb)",
                         (json.dumps(record, ensure_ascii=False),))
        self._ready = True
        return "postgresql:registro_despachos"
