"""Lectura multimodal de notas de pedido."""
from app.domain.multimodal.note import (VISION_PROMPT, VISION_SYSTEM,
                                        _extract_result_object, validate_note)


class NoteReading:
    def __init__(self, model, load_places, sample_image):
        self.model, self.load_places, self.sample_image = model, load_places, sample_image

    def read(self, data: bytes, mime: str) -> dict:
        if not data:
            raise ValueError("El archivo de imagen está vacío.")
        content = self.model.read_image(VISION_SYSTEM, VISION_PROMPT, mime, data)
        return validate_note(_extract_result_object(content), self.load_places)

    def read_sample(self) -> dict:
        return self.read(self.sample_image.read_bytes(), "image/png")
