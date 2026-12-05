from pathlib import Path
from datetime import datetime
import json
from langchain_core.tools import tool
from .config import REGISTRY_DIR

REQUIRED = ["fecha", "camion", "conductor", "mercados", "cajas",
            "kilometros", "duracion", "costo"]

def register_dispatch(data):
    missing = [key for key in REQUIRED if data.get(key) in (None, "", [], {})]
    if missing:
        return {"registrado": False,
                "faltantes": missing,
                "mensaje": "No se registró el despacho. Complete todos los campos obligatorios."}
    if not isinstance(data["mercados"], list) or not isinstance(data["cajas"], dict):
        return {"registrado": False, "faltantes": ["mercados/cajas deben tener formato válido"]}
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
    """Registra un despacho solo si están presentes los ocho datos obligatorios
    de la Política de Despacho, sección 10."""
    result = register_dispatch({
        "fecha": fecha, "camion": camion, "conductor": conductor,
        "mercados": mercados, "cajas": cajas, "kilometros": kilometros,
        "duracion": duracion, "costo": costo
    })
    return json.dumps(result, ensure_ascii=False)
