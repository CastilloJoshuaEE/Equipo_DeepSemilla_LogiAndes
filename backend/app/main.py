"""Punto de entrada: `uvicorn app.main:app`."""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.container import Container
from app.infrastructure.config.validation import validate_data
from app.presentation.api.routes import router

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("logiandes")


def create_app(container: Container | None = None) -> FastAPI:
    container = container or Container()
    app = FastAPI(title="LogiAndes API", version="2.0")
    app.state.container = container
    app.state.report = validate_data(container.cfg)
    for message in app.state.report["errors"]:
        log.error(message)
    for message in app.state.report["warnings"]:
        log.warning(message)

    def error(status: int, detail: str):
        return JSONResponse({"detail": detail}, status_code=status)

    @app.middleware("http")
    async def handle_errors(request: Request, call_next):
        # Dentro de CORS, para que el navegador pueda leer también los errores.
        try:
            return await call_next(request)
        except ValueError as exc:
            return error(400, str(exc))
        except FileNotFoundError:
            log.exception("Archivo faltante")
            return error(503, "Falta un archivo de datos en el servidor. Revise /health/ready.")
        except RuntimeError as exc:
            log.exception("Error de ejecución")
            return error(503, str(exc)[:300])
        except Exception as exc:
            log.exception("Error no controlado")
            return error(502, f"No se pudo completar la operación ({type(exc).__name__}).")

    app.add_middleware(CORSMiddleware, allow_origins=container.cfg.allowed_origins,
                       allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "X-Access-Key"])

    @app.get("/health", tags=["sistema"])
    def health():
        return {"status": "ok"}

    @app.get("/health/ready", tags=["sistema"])
    def ready():
        report = app.state.report
        return JSONResponse(report, status_code=200 if report["ok"] else 503)

    app.include_router(router)
    return app


app = create_app()
