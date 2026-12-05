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
