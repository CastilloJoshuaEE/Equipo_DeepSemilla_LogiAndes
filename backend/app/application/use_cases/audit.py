"""Registro de despachos: valida y solo entonces persiste."""
from datetime import datetime

from app.domain.audit.validation import validar_registro


class DispatchRegistry:
    def __init__(self, log):
        self.log = log

    def register(self, data: dict) -> dict:
        resultado = validar_registro(data)
        if resultado["faltantes"]:
            return {"registrado": False, "faltantes": resultado["faltantes"],
                    "mensaje": "No se registro el despacho. Complete todos los campos obligatorios."}
        if resultado["invalidos"]:
            return {"registrado": False, "invalidos": resultado["invalidos"],
                    "mensaje": "No se registro el despacho. Corrija los campos invalidos."}
        record = {"registrado_en": datetime.now().isoformat(timespec="seconds"), **data}
        location = self.log.append(record)
        return {"registrado": True, "archivo": location,
                "mensaje": "Despacho registrado correctamente."}
