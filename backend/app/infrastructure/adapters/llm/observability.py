"""Instrumentacion de Phoenix para el proyecto LogiAndes.

Phoenix es OPCIONAL. Si el servidor no esta corriendo en localhost:6006,
la app sigue funcionando sin observabilidad y solo muestra una advertencia
en la consola, sin llenar la salida de errores de conexion.

Uso en app.py:

    from src.observability import inicializar_phoenix
    PHOENIX_URL = inicializar_phoenix()
"""

import logging
import socket
import sys
from urllib.parse import urlparse

from app.infrastructure.config.settings import settings


_tracer_provider = None
_instrumentado = False
_motivo = ""


def motivo_no_disponible() -> str:
    """Por qué no se activó Phoenix en el último intento (vacío si está activo)."""
    return _motivo


def _phoenix_esta_corriendo(host=None, port=None, timeout=0.5) -> bool:
    """Comprueba si el servidor de Phoenix esta escuchando en host:port.

    Args:
        host: Host del servidor. Por defecto localhost.
        port: Puerto del servidor. Por defecto 6006.
        timeout: Segundos de espera para la conexion.

    Returns:
        True si el puerto esta abierto, False si no.
    """
    url = urlparse(settings.phoenix_url)
    host, port = host or url.hostname, port or url.port or 6006
    if host == "localhost":  # phoenix serve escucha en IPv4; en Windows localhost prueba antes IPv6
        host = "127.0.0.1"
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, ConnectionRefusedError):
        return False


def inicializar_phoenix(project_name="logiandes-proyecto"):
    """Inicializa Phoenix y la instrumentacion de LangChain, si esta disponible.

    - Si el servidor de Phoenix esta corriendo en localhost:6006, registra
      el tracer y activa LangChainInstrumentor.
    - Si el servidor no esta corriendo, no registra nada y devuelve None.
      La app sigue funcionando sin observabilidad.
    - Si Phoenix esta instalado pero falla la configuracion, tambien
      devuelve None y solo imprime una advertencia.

    Args:
        project_name: Nombre del proyecto en Phoenix.

    Returns:
        La URL de la interfaz de Phoenix si esta disponible, o None.
    """
    global _tracer_provider, _instrumentado, _motivo

    # Si ya se inicializo en esta sesion, devolver la URL sin repetir.
    if _tracer_provider is not None:
        return settings.phoenix_url

    # 1. Verificar que el servidor este corriendo antes de registrar.
    #    Asi evitamos crear un exportador que falle en segundo plano.
    if not _phoenix_esta_corriendo():
        _motivo = f"El backend no encuentra un servidor en {settings.phoenix_url}. Ejecuta 'phoenix serve'."
        print(
            "[Phoenix] Servidor no detectado en localhost:6006. "
            "La observabilidad queda desactivada. "
            "Para activarla, ejecuta 'phoenix serve' en otra terminal."
        )
        return None

    # 2. Intentar importar las librerias de Phoenix.
    try:
        from phoenix.otel import register
        from openinference.instrumentation.langchain import LangChainInstrumentor
    except ImportError as exc:
        _motivo = ("Phoenix está en marcha, pero faltan librerías en el Python que ejecuta el backend. "
                   "Detalle en la consola del backend.")
        print(f"[Phoenix] Python del backend: {sys.executable}")
        print(f'[Phoenix] Instala con: "{sys.executable}" -m pip install arize-phoenix openinference-instrumentation-langchain')
        print(f"[Phoenix] Librerias no instaladas: {exc}")
        print("[Phoenix] Instala con: pip install arize-phoenix openinference-instrumentation-langchain")
        return None

    # 3. Silenciar los loggers de OpenTelemetry para que no impriman
    #    reintentos de conexion si el servidor se cae a mitad de la sesion.
    for nombre in (
        "opentelemetry.exporter.otlp.proto.http.trace_exporter",
        "opentelemetry.sdk.trace.export",
        "opentelemetry.sdk.trace",
    ):
        logging.getLogger(nombre).setLevel(logging.CRITICAL)

    # 4. Registrar el tracer y activar la instrumentacion.
    try:
        _tracer_provider = register(
            project_name=project_name,
            endpoint=settings.phoenix_url.rstrip("/") + "/v1/traces",
            protocol="http/protobuf",
            batch=True,
        )
        if not _instrumentado:
            LangChainInstrumentor().instrument(tracer_provider=_tracer_provider)
            _instrumentado = True
        print("[Phoenix] Instrumentacion configurada correctamente.")
        _motivo = ""
        return settings.phoenix_url
    except Exception as exc:
        _tracer_provider = None
        _motivo = f"Phoenix no se pudo configurar ({type(exc).__name__}). Detalle en la consola del backend."
        print(f"[Phoenix] No se pudo configurar la instrumentacion: {exc}")
        return None
