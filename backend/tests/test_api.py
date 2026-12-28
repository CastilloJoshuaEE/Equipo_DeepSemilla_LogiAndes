import json
from pathlib import Path

from app.domain.routes.rules import VEHICLES

GOLDEN = json.loads((Path(__file__).parent / "data" / "golden_plans.json").read_text("utf-8"))


def stop(client, name, boxes, urgent=False):
    place = next(p for p in client.get("/api/v1/config").json()["mercados"] if p["Nombre"] == name)
    return {"mercado": name, "lat": float(place["LATITUD"]), "lon": float(place["LONGITUD"]),
            "cajas": boxes, "urgente": urgent}


def test_health_and_config(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").json()["ok"] is True
    data = client.get("/api/v1/config").json()
    assert data["vehiculos"] == VEHICLES and len(data["mercados"]) == 51


def test_plans_match_original_project(client):
    """Mismos km, tiempos, costos y horarios que el código original."""
    three = [{"camion": "LA-01", "paradas": [stop(client, "San Roque", 80, True)]},
             {"camion": "LA-02", "paradas": [stop(client, "Central", 120)]},
             {"camion": "LA-03", "paradas": [stop(client, "Iñaquito", 90)]}]
    four = [{"camion": "LA-02", "paradas": [
        stop(client, "San Roque", 80, True), stop(client, "Central", 120),
        stop(client, "Santa Clara", 60), stop(client, "Iñaquito", 90)]}]
    for trucks, expected in zip((three, four), GOLDEN):
        result = client.post("/api/v1/routes/plan", json={
            "camiones": trucks, "fecha_hora_salida": "2026-12-15 05:15"}).json()
        assert {k: v for k, v in result.items() if not k.startswith("mapa")} == expected
        for key in ("mapa_osm_html", "mapa_local_html"):
            assert "/" not in result[key]
            assert client.get(f"/api/v1/maps/{result[key]}").status_code == 200


def test_register_writes_json_line(client, cfg):
    record = {"fecha": "2026-12-15", "camion": "LA-02", "conductor": "Ana",
              "mercados": ["San Roque"], "cajas": {"San Roque": 80},
              "kilometros": 10, "duracion": "01:00", "costo": 30}
    bad = client.post("/api/v1/dispatches", json={**record, "conductor": ""}).json()
    assert bad["registrado"] is False and bad["faltantes"] == ["conductor"]
    assert client.post("/api/v1/dispatches", json=record).json()["registrado"] is True
    lines = (cfg.registry_dir / "registro_despachos.txt").read_text("utf-8").splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["conductor"] == "Ana"


def test_errors(client):
    bad = client.post("/api/v1/routes/plan", json={
        "camiones": [{"camion": "XX", "paradas": [{"mercado": "a", "cajas": 1}]}],
        "fecha_hora_salida": "mal"})
    assert bad.status_code == 400 and "XX" in bad.json()["detail"]
    assert client.get("/api/v1/maps/..%2F..%2F.env").status_code == 404
    assert client.get("/api/v1/maps/mapa_despacho_00000000.html").status_code == 404
    assert client.post("/api/v1/vision/notes",
                       files={"file": ("a.png", b"texto", "image/png")}).status_code == 415


def test_missing_key_is_reported(client, cfg):
    cfg.google_api_key = ""
    response = client.post("/api/v1/normative/query", json={"question": "multa"})
    assert response.status_code == 503 and "GOOGLE_API_KEY" in response.json()["detail"]


def test_cors(client):
    headers = {"Origin": "https://front.example", "Access-Control-Request-Method": "POST",
               "Access-Control-Request-Headers": "content-type,x-access-key"}
    ok = client.options("/api/v1/chat", headers=headers)
    assert ok.headers["access-control-allow-origin"] == "https://front.example"
    bad = client.options("/api/v1/chat", headers={**headers, "Origin": "https://otro.example"})
    assert "access-control-allow-origin" not in bad.headers
    error = client.post("/api/v1/routes/assign-trips", headers={"Origin": "https://front.example"},
                        json={"paradas": [{}], "capacidad": 1})
    assert error.status_code == 400 and "access-control-allow-origin" in error.headers


def test_access_key(client, cfg):
    cfg.access_key = "secreta"
    assert client.get("/api/v1/config").status_code == 401
    assert client.get("/api/v1/config", headers={"X-Access-Key": "secreta"}).status_code == 200
    assert client.get("/health").status_code == 200
