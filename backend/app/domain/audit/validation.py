"""Validación de los ocho campos obligatorios (Política, sección 10)."""


import re
from datetime import date

from app.domain.routes.rules import VEHICLES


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
