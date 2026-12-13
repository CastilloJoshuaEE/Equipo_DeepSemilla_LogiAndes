"""Configuracion central del proyecto LogiAndes.

Carga las rutas de los archivos, la clave de API y los modelos de Gemini
desde el archivo .env. Crea los directorios de salida y de registro si no
existen. Tambien define la planta y la flota.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Directorio principal del proyecto (dos niveles arriba de este archivo).
ROOT = Path(__file__).resolve().parent.parent

# Rutas de archivos y directorios.
GRAPH_FILE = ROOT / "datos_mapa" / "grafo_logiandes_drive.graphml"
KNOWLEDGE_DIR = ROOT / "base_conocimiento"
PLACES_FILE = ROOT / "datos_mapa" / "fichas_mercados_quito.txt"
IMAGE_FILE = ROOT / "imagenes" / "nota_pedido_san_roque.png"
CHROMA_DIR = ROOT / ".chroma"
OUTPUT_DIR = ROOT / "salidas"
REGISTRY_DIR = ROOT / "registros"

# Crear directorios automaticamente.
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
REGISTRY_DIR.mkdir(parents=True, exist_ok=True)

# Variables de entorno.
ENV_FILE = ROOT / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)
API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()

# Modelos de Google Gemini.
LLM_MODEL = "gemini-3.1-flash-lite"
EMBEDDING_MODEL = "gemini-embedding-2-preview"

# Ubicacion de la planta LogiAndes (junto al Mercado Quito Sur).
PLANT = {
    "mercado": "Planta LogiAndes (junto al Mercado Quito Sur)",
    "lat": -0.260120,
    "lon": -78.531237,
}

# Flota disponible. Las placas coinciden con la Politica de Despacho,
# seccion 3 (esto lo verifica test_placa_coincide_con_politica).
VEHICLES = {
    "LA-01": {"capacidad": 200, "placa": "PBA-1234"},
    "LA-02": {"capacidad": 200, "placa": "PBC-5671"},
    "LA-03": {"capacidad": 120, "placa": "PBD-9088"},
}

# Verificacion de configuracion (solo imprime advertencias, no falla).
if not ENV_FILE.exists():
    print(f"ADVERTENCIA: No se encontro el archivo: {ENV_FILE}")
if not API_KEY:
    print("ADVERTENCIA: GOOGLE_API_KEY no esta configurada.")
else:
    print("Configuracion de Gemini cargada correctamente.")
if not GRAPH_FILE.exists():
    print(f"ADVERTENCIA: No se encontro el grafo: {GRAPH_FILE}")
if not PLACES_FILE.exists():
    print(f"ADVERTENCIA: No se encontro el archivo de mercados: {PLACES_FILE}")
if not IMAGE_FILE.exists():
    print(f"ADVERTENCIA: No se encontro la imagen: {IMAGE_FILE}")