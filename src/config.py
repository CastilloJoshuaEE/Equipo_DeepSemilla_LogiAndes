
import os
from pathlib import Path
from dotenv import load_dotenv

# ==========================================
# DIRECTORIO PRINCIPAL DEL PROYECTO
# ==========================================

ROOT = Path(__file__).resolve().parent.parent

# ==========================================
# ARCHIVOS Y DIRECTORIOS
# ==========================================

GRAPH_FILE = ROOT / "datos_mapa" / "grafo_logiandes_drive.graphml"

KNOWLEDGE_DIR = ROOT / "base_conocimiento"

PLACES_FILE = ROOT / "datos_mapa" / "fichas_mercados_quito.txt"

IMAGE_FILE = ROOT / "imagenes" / "nota_pedido_san_roque.png"

CHROMA_DIR = ROOT / ".chroma"

OUTPUT_DIR = ROOT / "salidas"

REGISTRY_DIR = ROOT / "registros"

# Crear directorios automáticamente
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
REGISTRY_DIR.mkdir(parents=True, exist_ok=True)

# ==========================================
# CONFIGURACIÓN DE VARIABLES DE ENTORNO
# ==========================================

ENV_FILE = ROOT / ".env"

load_dotenv(dotenv_path=ENV_FILE, override=True)

API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()

# ==========================================
# MODELOS GOOGLE GEMINI
# ==========================================

LLM_MODEL = "gemini-3.1-flash-lite"

EMBEDDING_MODEL = "gemini-embedding-2-preview"

# ==========================================
# UBICACIÓN DE LA PLANTA LOGIANDES
# ==========================================

PLANT = {
    "mercado": "Planta LogiAndes (junto al Mercado Quito Sur)",
    "lat": -0.260120,
    "lon": -78.531237
}

# ==========================================
# CONFIGURACIÓN DE VEHÍCULOS
# ==========================================

VEHICLES = {
    "LA-01": {
        "capacidad": 200,
        "placa": "PBA-1234"
    },
    "LA-02": {
        "capacidad": 200,
        "placa": "PBC-5671"
    },
    "LA-03": {
        "capacidad": 120,
        "placa": "PBD-9088"
    }
}

# ==========================================
# VERIFICACIÓN DE CONFIGURACIÓN
# ==========================================

if not ENV_FILE.exists():
    print(f"ADVERTENCIA: No se encontró el archivo: {ENV_FILE}")

if not API_KEY:
    print("ADVERTENCIA: GOOGLE_API_KEY no está configurada.")
else:
    print("Configuración de Gemini cargada correctamente.")

if not GRAPH_FILE.exists():
    print(f"ADVERTENCIA: No se encontró el grafo: {GRAPH_FILE}")

if not PLACES_FILE.exists():
    print(f"ADVERTENCIA: No se encontró el archivo de mercados: {PLACES_FILE}")

if not IMAGE_FILE.exists():
    print(f"ADVERTENCIA: No se encontró la imagen: {IMAGE_FILE}")
