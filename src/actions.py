from pathlib import Path
from datetime import datetime, date
import json, re
from langchain_core.tools import tool
from .config import REGISTRY_DIR, VEHICLES

REQUIRED = ["fecha", "camion", "conductor", "mercados", "cajas",
            "kilometros", "duracion", "costo"]
FLOTA = set(VEHICLES.keys())

def _es_numero(valor):
    """True si el valor es int o float, y no bool (bool es subclase de int)."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _es_vacio(valor):
    """True si el valor es None, vacío, lista vacía o string sin contenido."""
    return (valor is None
            or valor in ([], {})
            or (isinstance(valor, str) and not valor.strip()))


def validar_registro(data):
    """Valida tipos y rangos, no solo presencia. Devuelve dict con
    faltantes (campos ausentes) e invalidos (campos con formato incorrecto)."""
    faltantes = [k for k in REQUIRED if _es_vacio(data.get(k))]
    if faltantes:
        return {"faltantes": faltantes, "invalidos": []}

    invalidos = []

    # Fecha debe ser AAAA-MM-DD y parseable
    try:
        date.fromisoformat(data["fecha"])
    except (ValueError, TypeError):
        invalidos.append("fecha: use formato AAAA-MM-DD")

    # Camión debe existir en la flota configurada
    if data["camion"] not in FLOTA:
        invalidos.append(f"camion: '{data['camion']}' no existe en la flota {sorted(FLOTA)}")

    # Kilómetros y costo deben ser números positivos
    if not (_es_numero(data["kilometros"]) and data["kilometros"] > 0):
        invalidos.append("kilometros: debe ser un número mayor que 0")
    if not (_es_numero(data["costo"]) and data["costo"] > 0):
        invalidos.append("costo: debe ser un número mayor que 0")

    # Duración: minutos numéricos positivos o formato HH:MM
    dur = data["duracion"]
    if not ((_es_numero(dur) and dur > 0)
            or (isinstance(dur, str) and re.fullmatch(r"\d{1,2}:\d{2}", dur))):
        invalidos.append("duracion: use minutos (número) o HH:MM")

    # Mercados y cajas deben coincidir en claves
    m, c = data["mercados"], data["cajas"]
    if not isinstance(m, list) or not isinstance(c, dict):
        invalidos.append("mercados/cajas: deben ser list y dict respectivamente")
    elif set(m) != set(c):
        invalidos.append(f"mercados y cajas no coinciden: {set(m) ^ set(c)}")
    else:
        for mercado, cantidad in c.items():
            if not (isinstance(cantidad, int) and not isinstance(cantidad, bool) and cantidad > 0):
                invalidos.append(f"cajas[{mercado}]: debe ser entero > 0")
                break

    return {"faltantes": [], "invalidos": invalidos}
def register_dispatch(data):
    """Registra un despacho solo si pasa la validación completa de tipos y rangos."""
    resultado = validar_registro(data)
    if resultado["faltantes"]:
        return {"registrado": False,
                "faltantes": resultado["faltantes"],
                "mensaje": "No se registró el despacho. Complete todos los campos obligatorios."}
    if resultado["invalidos"]:
        return {"registrado": False,
                "invalidos": resultado["invalidos"],
                "mensaje": "No se registró el despacho. Corrija los campos inválidos."}

    REGISTRY_DIR.mkdir(exist_ok=True, parents=True)
    filename = REGISTRY_DIR / "registro_despachos.txt"
    record = {
        "registrado_en": datetime.now().isoformat(timespec="seconds"),
        **data
    }
    with filename.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return {"registrado": True, "archivo": str(filename),
            "mensaje": "Despacho registrado correctamente."}

@tool
def registrar_despacho(fecha: str, camion: str, conductor: str,
                       mercados: list[str], cajas: dict,
                       kilometros: float, duracion: str, costo: float) -> str:
    """Registra un despacho solo si están presentes y son válidos los ocho
    datos obligatorios de la Política de Despacho, sección 10."""
    result = register_dispatch({
        "fecha": fecha, "camion": camion, "conductor": conductor,
        "mercados": mercados, "cajas": cajas, "kilometros": kilometros,
        "duracion": duracion, "costo": costo
    })
    return json.dumps(result, ensure_ascii=False)
