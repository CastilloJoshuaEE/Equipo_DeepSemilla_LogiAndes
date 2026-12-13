"""Acciones del agente de LogiAndes: registro de despachos.

Este modulo implementa el sistema de control del agente de accion.
Antes de escribir en el archivo de registro, valida que los ocho campos
obligatorios de la Politica de Despacho (seccion 10) esten presentes y
tengan tipos y rangos correctos. Si falta un campo o es invalido, no
escribe nada y devuelve el motivo del rechazo.
"""

from pathlib import Path
from datetime import datetime, date
import json
import re

from langchain_core.tools import tool
from src.routing import calculate_multiple_dispatches
from .config import REGISTRY_DIR, VEHICLES

# Los 8 campos obligatorios de la Politica de Despacho, seccion 10.
REQUIRED = ["fecha", "camion", "conductor", "mercados", "cajas",
            "kilometros", "duracion", "costo"]

# Flota valida segun config.py.
FLOTA = set(VEHICLES.keys())


def _es_numero(valor) -> bool:
    """Devuelve True si el valor es int o float, y False si es bool.

    Args:
        valor: Cualquier valor a evaluar.

    Returns:
        True si es un numero real (int o float) y no un booleano.

    Note:
        Se excluye bool porque en Python `isinstance(True, int)` es True,
        y un booleano no es un kilometraje ni un costo valido.
    """
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _es_vacio(valor) -> bool:
    """Devuelve True si el valor es None, vacio, lista vacia o string sin contenido.

    Args:
        valor: Cualquier valor a evaluar.

    Returns:
        True si el valor se considera vacio para efectos de validacion.
    """
    return (valor is None
            or valor in ([], {})
            or (isinstance(valor, str) and not valor.strip()))


def validar_registro(data: dict) -> dict:
    """Valida tipos y rangos de un despacho, no solo la presencia de campos.

    Args:
        data: Diccionario con los datos del despacho. Debe contener las
            claves de `REQUIRED`.

    Returns:
        Un diccionario con dos listas:
        - `faltantes`: nombres de los campos ausentes o vacios.
        - `invalidos`: mensajes en espanol de los campos con formato
          incorrecto (fecha, camion, kilometros, costo, duracion,
          mercados o cajas).

    Example:
        >>> validar_registro({
        ...     "fecha": "2026-12-15", "camion": "LA-02",
        ...     "conductor": "", "mercados": ["San Roque"],
        ...     "cajas": {"San Roque": 80}, "kilometros": 10,
        ...     "duracion": "01:00", "costo": 30,
        ... })
        {'faltantes': ['conductor'], 'invalidos': []}
    """
    faltantes = [k for k in REQUIRED if _es_vacio(data.get(k))]
    if faltantes:
        return {"faltantes": faltantes, "invalidos": []}

    invalidos = []

    # Fecha debe ser AAAA-MM-DD y parseable.
    try:
        date.fromisoformat(data["fecha"])
    except (ValueError, TypeError):
        invalidos.append("fecha: use formato AAAA-MM-DD")

    # Camion debe existir en la flota configurada.
    if data["camion"] not in FLOTA:
        invalidos.append(
            f"camion: '{data['camion']}' no existe en la flota {sorted(FLOTA)}"
        )

    # Kilometros y costo deben ser numeros positivos.
    if not (_es_numero(data["kilometros"]) and data["kilometros"] > 0):
        invalidos.append("kilometros: debe ser un numero mayor que 0")
    if not (_es_numero(data["costo"]) and data["costo"] > 0):
        invalidos.append("costo: debe ser un numero mayor que 0")

    # Duracion: minutos numericos positivos o formato HH:MM.
    dur = data["duracion"]
    if not ((_es_numero(dur) and dur > 0)
            or (isinstance(dur, str) and re.fullmatch(r"\d{1,2}:\d{2}", dur))):
        invalidos.append("duracion: use minutos (numero) o HH:MM")

    # Mercados y cajas deben coincidir en claves.
    m, c = data["mercados"], data["cajas"]
    if not isinstance(m, list) or not isinstance(c, dict):
        invalidos.append("mercados/cajas: deben ser list y dict respectivamente")
    elif set(m) != set(c):
        invalidos.append(f"mercados y cajas no coinciden: {set(m) ^ set(c)}")
    else:
        for mercado, cantidad in c.items():
            if not (isinstance(cantidad, int)
                    and not isinstance(cantidad, bool)
                    and cantidad > 0):
                invalidos.append(f"cajas[{mercado}]: debe ser entero > 0")
                break

    return {"faltantes": [], "invalidos": invalidos}


def register_dispatch(data: dict) -> dict:
    """Registra un despacho solo si pasa la validacion completa de tipos y rangos.

    Args:
        data: Diccionario con los ocho campos obligatorios del despacho.

    Returns:
        Un diccionario con:
        - `registrado`: True si se escribio en el archivo, False si no.
        - `faltantes` o `invalidos`: el motivo del rechazo cuando aplica.
        - `archivo`: ruta del archivo de registro (solo si se registro).
        - `mensaje`: texto descriptivo del resultado.

    Note:
        El archivo de registro se guarda en `REGISTRY_DIR` con el nombre
        `registro_despachos.txt`, una linea JSON por despacho. Cada linea
        incluye la marca de tiempo `registrado_en` en formato ISO.
    """
    resultado = validar_registro(data)
    if resultado["faltantes"]:
        return {"registrado": False,
                "faltantes": resultado["faltantes"],
                "mensaje": "No se registro el despacho. Complete todos los campos obligatorios."}
    if resultado["invalidos"]:
        return {"registrado": False,
                "invalidos": resultado["invalidos"],
                "mensaje": "No se registro el despacho. Corrija los campos invalidos."}

    REGISTRY_DIR.mkdir(exist_ok=True, parents=True)
    filename = REGISTRY_DIR / "registro_despachos.txt"
    record = {
        "registrado_en": datetime.now().isoformat(timespec="seconds"),
        **data,
    }
    with filename.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return {"registrado": True, "archivo": str(filename),
            "mensaje": "Despacho registrado correctamente."}


@tool
def registrar_despacho(fecha: str, camion: str, conductor: str,
                       mercados: list[str], cajas: dict,
                       kilometros: float, duracion: str, costo: float) -> str:
    """Registra un despacho solo si estan presentes y son validos los ocho
    datos obligatorios de la Politica de Despacho, seccion 10.

    Args:
        fecha: Fecha del despacho en formato AAAA-MM-DD.
        camion: Identificador del camion (LA-01, LA-02 o LA-03).
        conductor: Nombre completo del conductor.
        mercados: Lista de nombres oficiales de los mercados.
        cajas: Diccionario mercado -> cantidad de cajas (enteros > 0).
        kilometros: Kilometros totales del despacho (numero > 0).
        duracion: Duracion en minutos (numero) o formato HH:MM.
        costo: Costo total en USD (numero > 0).

    Returns:
        Un string JSON con el resultado del registro. Si el despacho se
        registro, incluye `registrado: true` y la ruta del archivo. Si no,
        incluye `registrado: false` y el motivo del rechazo.
    """
    result = register_dispatch({
        "fecha": fecha, "camion": camion, "conductor": conductor,
        "mercados": mercados, "cajas": cajas, "kilometros": kilometros,
        "duracion": duracion, "costo": costo,
    })
    return json.dumps(result, ensure_ascii=False)
@tool
def calcular_rutas_multiples(camiones: list[dict], fecha_hora_salida: str) -> str:
    """Calcula el plan de varios camiones en una sola operacion.

    Genera un solo mapa con todas las rutas, usando un color distinto por
    camion. Es la tool que debe usar el orquestador cuando el usuario pide
    planificar con dos o mas camiones.

    Args:
        camiones: Lista de diccionarios, cada uno con:
            - ``camion``: identificador (LA-01, LA-02, LA-03).
            - ``paradas``: lista de paradas con mercado, lat, lon, cajas, urgente.
        fecha_hora_salida: Fecha y hora en formato AAAA-MM-DD HH:MM.

    Returns:
        Un string JSON con el plan de cada camion, los totales y la ruta
        del mapa unico con todas las rutas.
    """
    try:
        result = calculate_multiple_dispatches(camiones, fecha_hora_salida)
        return json.dumps(result, ensure_ascii=False, indent=2)
    except ValueError as exc:
        return f"ERROR DE VALIDACION: {exc}"
    except Exception as exc:
        return f"ERROR AL CALCULAR LAS RUTAS: {type(exc).__name__}: {exc}"