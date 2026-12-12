from src.actions import register_dispatch
from src.routing import assign_trips, zone_for

def test_vehicle_capacity_split():
    stops = [
        {"mercado":"San Roque","cajas":80,"urgente":True},
        {"mercado":"Central","cajas":120,"urgente":False},
        {"mercado":"Santa Clara","cajas":60,"urgente":False},
        {"mercado":"Iñaquito","cajas":90,"urgente":False},
    ]
    trips = assign_trips(stops, 200)
    assert len(trips) == 2
    assert all(sum(p["cajas"] for p in trip) <= 200 for trip in trips)

def test_zones():
    assert zone_for("San Roque") == "A"
    assert zone_for("Iñaquito") == "B"
    assert zone_for("Quito Sur") == "C"

def test_registry_rejects_missing_driver(tmp_path, monkeypatch):
    import src.actions as actions
    monkeypatch.setattr(actions, "REGISTRY_DIR", tmp_path)
    result = register_dispatch({
        "fecha":"2026-12-15", "camion":"LA-02", "conductor":"",
        "mercados":["San Roque"], "cajas":{"San Roque":80},
        "kilometros":10, "duracion":"01:00", "costo":30
    })
    assert result["registrado"] is False
    assert "conductor" in result["faltantes"]


def test_gemini_content_is_rendered_as_plain_text():
    from src.utils import content_to_text
    content = [{
        "type": "text",
        "text": "La multa es de USD 60. [Reglamento – sección 8]",
        "extras": {"signature": "NO_DEBE_MOSTRARSE"},
    }]
    result = content_to_text(content)
    assert result == "La multa es de USD 60. [Reglamento – sección 8]"
    assert "signature" not in result
    assert "NO_DEBE_MOSTRARSE" not in result


def test_gemini_content_supports_multiple_text_blocks():
    from src.utils import content_to_text
    content = [
        {"type": "text", "text": "Primera parte."},
        {"type": "text", "text": "Segunda parte."},
    ]
    assert content_to_text(content) == "Primera parte.\n\nSegunda parte."

def test_placa_coincide_con_politica():
    """E1: las placas de config.py deben coincidir con la política sección 3."""
    from src.config import VEHICLES
    assert VEHICLES["LA-01"]["placa"] == "PBA-1234"
    assert VEHICLES["LA-02"]["placa"] == "PBC-5671"
    assert VEHICLES["LA-03"]["placa"] == "PBD-9088"


def test_resolver_mercado_santa_clara():
    """E2: 'Santa Clara' debe resolver a Santa Clara, no a la lista ambigua."""
    from src.agents import buscar_mercados
    resultado = buscar_mercados.invoke({"consulta": "Santa Clara"})
    assert "Santa Clara" in resultado
    assert "RESULTADOS AMBIGUOS" not in resultado


def test_resolver_mercado_san_roque():
    """E2: 'Mercado San Roque' debe resolver a San Roque."""
    from src.agents import buscar_mercados
    resultado = buscar_mercados.invoke({"consulta": "Mercado San Roque"})
    assert "San Roque" in resultado


def test_registro_rechaza_kilometros_cero():
    """E6: kilómetros 0 debe rechazarse."""
    from src.actions import register_dispatch
    resultado = register_dispatch({
        "fecha": "2026-12-15", "camion": "LA-02", "conductor": "Juan",
        "mercados": ["San Roque"], "cajas": {"San Roque": 80},
        "kilometros": 0, "duracion": "01:00", "costo": 30,
    })
    assert resultado["registrado"] is False
    assert any("kilometros" in inv for inv in resultado["invalidos"])


def test_registro_rechaza_fecha_invalida():
    """E6: fecha 'cualquier cosa' debe rechazarse."""
    from src.actions import register_dispatch
    resultado = register_dispatch({
        "fecha": "cualquier cosa", "camion": "LA-02", "conductor": "Juan",
        "mercados": ["San Roque"], "cajas": {"San Roque": 80},
        "kilometros": 10, "duracion": "01:00", "costo": 30,
    })
    assert resultado["registrado"] is False
    assert any("fecha" in inv for inv in resultado["invalidos"])
def test_vision_rechaza_cajas_negativas(monkeypatch, tmp_path):
    """E10: si Gemini devuelve cajas=-3, la nota debe rechazarse."""
    import src.vision as vision

    monkeypatch.setattr(vision, "_extract_result_object",
                        lambda content: {"mercado": "San Roque", "cajas": -3})
    monkeypatch.setattr(vision, "API_KEY", "fake_key")
    monkeypatch.setattr(vision, "ChatGoogleGenerativeAI", lambda **kw: type("LLM", (), {
        "invoke": lambda self, msgs: type("Resp", (), {"content": "{}"})()
    })())

    # Archivo PNG mínimo para que open() funcione
    img = tmp_path / "nota.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")

    resultado = vision.read_order_image(img)
    assert resultado["valida"] is False
    assert "entero mayor que 0" in resultado["motivo_rechazo"]


def test_vision_convierte_string_numerico(monkeypatch, tmp_path):
    """E10: si Gemini devuelve cajas='80', debe convertirse a int 80."""
    import src.vision as vision

    monkeypatch.setattr(vision, "_extract_result_object",
                        lambda content: {"mercado": "San Roque", "cajas": "80"})
    monkeypatch.setattr(vision, "API_KEY", "fake_key")
    monkeypatch.setattr(vision, "ChatGoogleGenerativeAI", lambda **kw: type("LLM", (), {
        "invoke": lambda self, msgs: type("Resp", (), {"content": "{}"})()
    })())

    img = tmp_path / "nota.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")

    resultado = vision.read_order_image(img)
    assert resultado["cajas"] == 80
    assert isinstance(resultado["cajas"], int)