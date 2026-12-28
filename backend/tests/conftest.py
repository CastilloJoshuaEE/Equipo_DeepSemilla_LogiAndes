import pytest
from fastapi.testclient import TestClient

from app.container import Container
from app.infrastructure.config.settings import Settings
from app.main import create_app


@pytest.fixture
def cfg(tmp_path):
    """Ejecución aislada: sin clave real, sin base de datos, disco temporal."""
    return Settings(google_api_key="clave-ficticia", database_url="", access_key="",
                    allowed_origins=["https://front.example"], runtime_dir=tmp_path,
                    graph_cache_file=tmp_path / "grafo.pkl")


@pytest.fixture
def container(cfg):
    return Container(cfg)


@pytest.fixture
def client(container):
    return TestClient(create_app(container))
