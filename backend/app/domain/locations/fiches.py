"""Interpretación de las fichas de mercados (texto separado por '---')."""


def parse_fiches_text(raw: str) -> list:
    """Devuelve un dict por ficha que tenga ID, LATITUD y LONGITUD."""
    places = []
    for block in raw.split("---"):
        fields = {}
        for line in block.strip().splitlines():
            if ": " in line:
                key, value = line.split(": ", 1)
                fields[key.strip()] = value.strip()
        if fields.get("ID") and fields.get("LATITUD") and fields.get("LONGITUD"):
            places.append(fields)
    return places


def index_zone(name: str) -> str:
    """Zona guardada en la metadata del índice (comportamiento original).

    No normaliza la ñ: "Iñaquito" queda como "C" en la metadata, aunque las
    rutas (`zone_for`) lo clasifican como "B". Ver docs/architecture/limitaciones.md.
    """
    n = name.lower()
    if n in {"central", "san roque", "san francisco", "santa clara", "arenas"}:
        return "A"
    if n in {"inaquito", "la floresta", "america", "vicentina"}:
        return "B"
    return "C"
