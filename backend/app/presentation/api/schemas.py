from pydantic import BaseModel, Field


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class PlaceQuery(BaseModel):
    query: str = Field(min_length=1, max_length=500)


class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=8000)
    thread_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    image_result: dict | None = None
    has_history: bool = False


class Truck(BaseModel):
    camion: str
    paradas: list[dict] = Field(min_length=1, max_length=12)


class PlanRequest(BaseModel):
    camiones: list[Truck] = Field(min_length=1, max_length=3)
    fecha_hora_salida: str


class AssignRequest(BaseModel):
    paradas: list[dict] = Field(min_length=1, max_length=50)
    capacidad: int = Field(gt=0)


class ZonesRequest(BaseModel):
    mercados: list[str] = Field(max_length=100)
