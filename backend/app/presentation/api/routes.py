"""Endpoints /api/v1 agrupados por responsabilidad. Sin lógica de negocio."""
import re
import secrets

from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from app.domain.routes.heuristics import assign_trips
from app.domain.routes.rules import VEHICLES
from app.domain.routes.schedule import zone_for

from . import schemas

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAP_NAME = re.compile(r"mapa_despacho_(osm_)?[0-9a-f]{8}\.html")


def container(request: Request):
    return request.app.state.container


def require_access(request: Request, x_access_key: str = Header(default="")):
    expected = request.app.state.container.cfg.access_key
    if expected and not secrets.compare_digest(x_access_key.encode(), expected.encode()):
        raise HTTPException(401, "Clave de acceso inválida o ausente.")


router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_access)])


@router.get("/config", tags=["sistema"], summary="Flota, mercados y enlaces")
def config(c=Depends(container)):
    return {"vehiculos": VEHICLES, "mercados": c.load_places(),
            "phoenix_url": c.observability_url(), "persistencia": bool(c.cfg.database_url)}


@router.get("/observability", tags=["sistema"], summary="Detectar Phoenix en este momento")
def observability(c=Depends(container)):
    return c.observability_status()


@router.get("/sample-image", tags=["multimodal"])
def sample_image(c=Depends(container)):
    return FileResponse(c.cfg.image_file, media_type="image/png")


@router.post("/vision/notes", tags=["multimodal"], summary="Leer nota (sin archivo: la de ejemplo)")
def read_note(file: UploadFile | None = File(default=None), c=Depends(container)):
    if file is None:
        return c.vision.read_sample()
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "La imagen supera 8 MB.")
    if not data:
        raise HTTPException(400, "El archivo de imagen está vacío.")
    if data.startswith(b"\x89PNG"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    else:
        raise HTTPException(415, "Solo se admiten imágenes PNG o JPG.")
    return c.vision.read(data, mime)


@router.post("/chat", tags=["conversación"])
def chat(body: schemas.ChatRequest, c=Depends(container)):
    return c.conversation.send(body.message, body.thread_id, body.image_result, body.has_history)


@router.post("/knowledge/index", tags=["normativa"], summary="Construir o verificar índices")
def build_index(c=Depends(container)):
    return c.vector_store.build()


@router.post("/normative/query", tags=["normativa"])
def normative(body: schemas.Question, c=Depends(container)):
    return {"respuesta": c.normative.answer(body.question)}


@router.post("/places/search", tags=["lugares"])
def search_places(body: schemas.PlaceQuery, c=Depends(container)):
    return {"resultado": c.places.search(body.query)}


@router.post("/routes/plan", tags=["rutas"], summary="CVRP de uno a tres camiones")
def plan(body: schemas.PlanRequest, c=Depends(container)):
    result = c.planning.multiple([t.model_dump() for t in body.camiones], body.fecha_hora_salida)
    for key in ("mapa_html", "mapa_osm_html", "mapa_local_html"):
        if result.get(key):
            result[key] = result[key].replace("\\", "/").rsplit("/", 1)[-1]
    return result


@router.post("/routes/assign-trips", tags=["rutas"])
def trips(body: schemas.AssignRequest):
    try:
        return {"viajes": assign_trips(body.paradas, body.capacidad)}
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Parada incompleta: {exc}") from exc


@router.post("/routes/zones", tags=["rutas"])
def zones(body: schemas.ZonesRequest):
    return {name: zone_for(name) for name in body.mercados}


@router.get("/maps/{name}", tags=["rutas"])
def get_map(name: str, c=Depends(container)):
    path = c.cfg.output_dir / name
    if not MAP_NAME.fullmatch(name) or not path.is_file():
        raise HTTPException(404, "Mapa no disponible (puede haberse borrado al reiniciar).")
    return FileResponse(path, media_type="text/html")


@router.post("/dispatches", tags=["auditoría"], summary="Validar y registrar un despacho")
def register(data: dict, c=Depends(container)):
    return c.audit.register(data)


@router.post("/evaluation/judge", tags=["evaluación"], summary="LLM-as-Judge (10 casos)")
def judge(c=Depends(container)):
    return {"resultados": c.evaluate_conversations()}
