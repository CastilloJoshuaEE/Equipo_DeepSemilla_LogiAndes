from app.container import Container
from app.domain.routes.heuristics import assign_trips
from app.domain.routes.schedule import zone_for

_container = Container()


def register_dispatch(data):
    return _container.audit.register(data)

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


def test_placa_coincide_con_politica():
    """E1: las placas de config.py deben coincidir con la política sección 3."""
    from app.domain.routes.rules import VEHICLES
    assert VEHICLES["LA-01"]["placa"] == "PBA-1234"
    assert VEHICLES["LA-02"]["placa"] == "PBC-5671"
    assert VEHICLES["LA-03"]["placa"] == "PBD-9088"


def test_resolver_mercado_santa_clara():
    """E2: 'Santa Clara' debe resolver a Santa Clara, no a la lista ambigua."""
    resultado = _container.places.search("Santa Clara")
    assert "Santa Clara" in resultado
    assert "RESULTADOS AMBIGUOS" not in resultado


def test_resolver_mercado_san_roque():
    """E2: 'Mercado San Roque' debe resolver a San Roque."""
    resultado = _container.places.search("Mercado San Roque")
    assert "San Roque" in resultado


def test_registro_rechaza_kilometros_cero():
    """E6: kilómetros 0 debe rechazarse."""
    resultado = register_dispatch({
        "fecha": "2026-12-15", "camion": "LA-02", "conductor": "Juan",
        "mercados": ["San Roque"], "cajas": {"San Roque": 80},
        "kilometros": 0, "duracion": "01:00", "costo": 30,
    })
    assert resultado["registrado"] is False
    assert any("kilometros" in inv for inv in resultado["invalidos"])


def test_registro_rechaza_fecha_invalida():
    """E6: fecha 'cualquier cosa' debe rechazarse."""
    resultado = register_dispatch({
        "fecha": "cualquier cosa", "camion": "LA-02", "conductor": "Juan",
        "mercados": ["San Roque"], "cajas": {"San Roque": 80},
        "kilometros": 10, "duracion": "01:00", "costo": 30,
    })
    assert resultado["registrado"] is False
    assert any("fecha" in inv for inv in resultado["invalidos"])
