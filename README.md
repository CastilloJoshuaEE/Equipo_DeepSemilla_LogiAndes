# DeepSemilla – LogiAndes

**Proyecto Final 2026 – Semillero de Inteligencia Artificial**
Asistente conversacional para planificación y optimización de despachos de productos lácteos en Quito.

Asistente conversacional para planificar despachos de lácteos en Quito (Semillero de IA, Netlife).
Integrantes: Joshúa Castillo y Justin Delgado. Las reglas y costos son ficticios.

Monolito modular con arquitectura hexagonal / Clean: **backend FastAPI** (Render) y **frontend Streamlit ejecutado en el navegador con stlite** (Vercel).

## Índice

1. [Objetivo y alcance](#1-objetivo-y-alcance)
2. [Integrantes](#2-integrantes)
3. [Arquitectura y agentes](#3-arquitectura-y-agentes)
4. [Algoritmo de rutas](#4-algoritmo-de-rutas)
5. [Tecnologías](#5-tecnologías)
6. [Instalación y configuración](#6-instalación-y-configuración)
7. [Ejecución y documentación](#7-ejecución-y-documentación)
8. [Escenario de demostración](#8-escenario-de-demostración)
9. [Decisiones de RAG y experimentación](#9-decisiones-de-rag-y-experimentación)
10. [Prompts y controles](#10-prompts-y-controles)
11. [Limitaciones conocidas](#11-limitaciones-conocidas)
12. [Seguridad y repositorio](#12-seguridad-y-repositorio)
13. [Documentación del proyecto](#documentación-del-proyecto)

## 1. Objetivo y alcance

Implementar un asistente con LangChain y Google Gemini que consulte las reglas internas de LogiAndes, identifique mercados a partir de lenguaje natural, planifique rutas sobre el grafo vial entregado y registre despachos con validación.

La empresa y sus reglas son ficticias. Los mercados y sus coordenadas proceden de las fichas del Geoportal de Quito incluidas por el docente; el grafo vial procede de OpenStreetMap.

## 2. Integrantes

- Castillo Merejildo Joshúa Javier.
- Delgado Justin.
- Empresa asignada: LogiAndes S.A. – Equipo 1.

## 3. Arquitectura y agentes

La aplicación utiliza Streamlit como interfaz y LangChain como orquestador. El orquestador coordina agentes especializados y herramientas independientes:

```mermaid
flowchart TD
    U[Usuario / Streamlit] --> O[Orquestador LangChain]
    O --> N[Agente Normativa]
    O --> L[Agente Lugares]
    O --> R[Tool de Rutas CVRP]
    O --> V[Agente Multimodal Gemini Vision]
    O --> A[Agente Acción / Registro]
    N --> C1[(Chroma normativa)]
    L --> C2[(Chroma lugares)]
    R --> G[OSMnx + NetworkX]
    G --> D[Dijkstra: matriz de distancias]
    D --> H[Vecino más cercano + 2-opt]
    H --> M[Mapa Folium HTML]
    A --> T[registro_despachos.txt]
```

### Componentes principales

1. **Normativa (RAG):** divide los dos documentos originales por secciones numeradas. Cada sección se almacena como un chunk independiente. Utiliza Gemini Embeddings y Chroma con distancia coseno. Las respuestas se basan en los fragmentos recuperados y citan archivo y sección.
2. **Lugares:** crea un documento por ficha de mercado. Las coordenadas `LATITUD` y `LONGITUD` se conservan en metadata, no en el texto embebido, para alimentar las rutas y el mapa.
3. **Rutas:** recibe mercados identificados, cantidades, urgencia, vehículo y hora. Obtiene nodos cercanos con `ox.distance.nearest_nodes`, calcula distancias mediante Dijkstra y ordena las visitas con vecino más cercano y 2-opt. Cada viaje inicia y termina en la planta.
4. **Multimodal:** Gemini Vision extrae mercado, comerciante, producto, cajas, urgencia y fecha de las notas de pedido.
5. **Acción:** valida los ocho datos obligatorios de la sección 10 de la política y, únicamente si están completos, añade un registro JSON por línea al archivo TXT.
6. **Orquestador:** utiliza `create_agent`, Gemini e `InMemorySaver`; `thread_id` conserva el contexto entre turnos durante la sesión.

### Funcionalidades y ubicación en el código

| Funcionalidad                                                          | Dónde está ahora (`backend/app/`)           |
| ---------------------------------------------------------------------- | ----------------------------------------------- |
| Orquestador LangChain con 6 herramientas y el mismo prompt             | `infrastructure/adapters/llm/`                |
| Memoria `InMemorySaver` por `thread_id`                            | `adapters/persistence/checkpoint.py`          |
| RAG normativo (top_k=4, distancia ≤ 0.75)                             | `application/use_cases/normative.py`          |
| Búsqueda de mercados (nombre, ambigüedad, semántica)                | `application/use_cases/places.py`             |
| Dijkstra sobre GraphML                                                 | `adapters/geospatial/road_network.py`         |
| CVRP, vecino más cercano, 2-opt, orden exacto, ventanas, pico y placa | `domain/routes/`                              |
| Mapas Folium (con OSM y grafo local), 1 a 3 camiones                   | `adapters/geospatial/folium_maps.py`          |
| Lectura de notas con Gemini Vision                                     | `use_cases/vision.py`, `domain/multimodal/` |
| Validación y registro JSON de despachos                               | `use_cases/audit.py`, `domain/audit/`       |
| LLM-as-Judge                                                           | `adapters/llm/judge.py`                       |
| Phoenix (opcional, local)                                              | `adapters/llm/observability.py`               |

En la interfaz (`frontend/src/`) siguen la barra lateral, las cuatro pestañas y la visita guiada.

### Estructura

```
backend/   app/{presentation,application,domain,infrastructure,shared}
           base_conocimiento/ datos_mapa/ imagenes/   
           data/chroma_seed/            
           scripts/  tests/  requirements*.txt  Dockerfile  .env.example
frontend/  src/{app.py,config.py,services,views,components}  build.mjs  vercel.json
docs/      architecture/  decisions/  original/  pruebas.md
render.yaml
```

## 4. Algoritmo de rutas

El problema se modela como un CVRP con flota seleccionada y capacidad por viaje. El proceso es:

1. Ordenar pedidos por urgencia, pertenencia a Zona A y cantidad descendente, según la política.
2. Agrupar pedidos sin superar la capacidad del camión. Un pedido no se divide.
3. Construir la matriz de distancias entre la planta y los mercados mediante Dijkstra sobre el grafo `.graphml`.
4. Obtener un orden inicial con vecino más cercano.
5. Aplicar 2-opt para intentar reducir los kilómetros.
6. Calcular tiempos con las velocidades de planificación de la política, incorporar esperas por ventanas de descarga de zonas A/B y pico y placa, sumar tiempos de descarga y calcular costos.

El tiempo de descarga es de 15 minutos más un minuto por cada diez cajas. El costo se calcula así:

`km * 0.85 + horas_conductor * 6.50 + viajes * 12.00`

Para viajes de hasta ocho paradas se calcula también el mejor orden mediante permutación exacta. Se informa la distancia de la heurística, la distancia óptima y la brecha porcentual. La planificación y el mapa utilizan siempre la ruta heurística.

**Alcance de la aproximación:** las longitudes y caminos proceden del grafo vial. Las velocidades se aproximan por zona de destino según la política interna; no existen velocidades históricas por tramo. Los horarios de descarga de Zona A y las restricciones de placa se muestran como advertencias que deben validarse antes de ejecutar el despacho. El cálculo no sustituye la verificación del jefe de logística. La política no define tiempo de recarga, por lo que el prototipo asume cero minutos entre viajes; esta hipótesis debe explicarse en la exposición.

## 5. Tecnologías

- Python 3.10 o superior.
- LangChain 1.x (`create_agent`).
- Google Gemini `gemini-3.1-flash-lite`.
- Google Embeddings `gemini-embedding-2-preview`.
- ChromaDB, con colecciones separadas y métrica coseno.
- OSMnx y NetworkX para Dijkstra.
- Folium para mapas HTML.
- Streamlit para la interfaz.
- FastAPI para el backend.
- stlite para el frontend en el navegador.
- PostgreSQL (Neon, opcional) para persistencia.
- Render para el despliegue del backend.
- Vercel para el despliegue del frontend.

## 6. Instalación y configuración

Crear y activar un entorno virtual:

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
```

Crear el archivo `.env` a partir de `.env.example` y configurar la clave:

```env
GOOGLE_API_KEY=TU_CLAVE_DE_GOOGLE_AI_STUDIO
```

La clave se obtiene en https://aistudio.google.com/apikey. No se debe subir el archivo `.env` al repositorio.

### Variables de entorno

| Variable                                                             | Dónde  | Uso                                                                                        |
| -------------------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------ |
| `GOOGLE_API_KEY`                                                   | Render  | Obligatoria para chat, RAG y visión                                                       |
| `ALLOWED_ORIGINS`                                                  | Render  | URL exacta de Vercel, sin barra final (CORS)                                               |
| `APP_ACCESS_KEY`                                                   | Render  | Recomendada: sin ella cualquiera con la URL gasta tu cuota. Se escribe en la barra lateral |
| `DATABASE_URL`                                                     | Render  | Opcional: PostgreSQL para conservar registros y memoria                                    |
| `LLM_MODEL`, `EMBEDDING_MODEL`, `RUNTIME_DIR`, `PHOENIX_URL` | backend | Opcionales                                                                                 |
| `BACKEND_URL`                                                      | Vercel  | URL de Render (único punto: `frontend/src/config.py`)                                   |

## 7. Ejecución y documentación

### Ejecución local

Windows: ejecutar `INICIAR_WINDOWS.bat`. En otros sistemas, dos terminales:

```bash
# Terminal 1: API  -> http://localhost:8000/docs
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # escribir GOOGLE_API_KEY
python scripts/build_assets.py
uvicorn app.main:app --port 8000

# Terminal 2: interfaz -> http://localhost:8501
cd frontend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run src/app.py
```

Pruebas: `cd backend && pip install -r requirements-dev.txt && pytest`
Experimentos originales: `python scripts/experiments/experimentos_rag.py`
Phoenix (opcional): `pip install -r requirements-observability.txt` y `phoenix serve`.

### Ejecución con Streamlit directo

Desde la carpeta raíz, iniciar la aplicación:

```bash
streamlit run app.py
```

Antes de consultar, seleccionar en la barra lateral **Construir / verificar bases vectoriales** para crear las colecciones Chroma persistentes. Después se pueden utilizar las pestañas Asistente, Lectura de nota y Planificación directa.

Comprobación rápida de fichas desde la terminal:

```bash
python -c "from src.knowledge import parse_place_fiches; print('Fichas:', len(parse_place_fiches()))"
```

Generación de documentación técnica con pdoc:

```bash
pdoc src -o docs_html --docformat google
```

En Windows, abrir el resultado con:

```bash
start docs_html/index.html
```

### Despliegue

**Render (backend).** Subir el repositorio a Git → *New → Blueprint* (lee `render.yaml`) → completar `GOOGLE_API_KEY`, `APP_ACCESS_KEY` y, si se usa, `DATABASE_URL`. Comprobar `https://TU-API.onrender.com/health/ready`.

**Vercel (frontend).** *Add New → Project* → mismo repositorio → **Root Directory: `frontend`** → variable `BACKEND_URL=https://TU-API.onrender.com` → *Deploy*. Después, volver a Render y poner `ALLOWED_ORIGINS=https://TU-APP.vercel.app`. Si cambia `BACKEND_URL`, hay que volver a desplegar en Vercel.

**Neon (opcional).** Crear un proyecto gratuito y pegar su cadena de conexión (`postgresql://...?sslmode=require`) en `DATABASE_URL`. Las tablas se crean solas. Consultar registros: `SELECT creado, datos FROM registro_despachos ORDER BY id DESC;`

**Docker (alternativa).** `docker build -t logiandes backend && docker run -p 8000:8000 --env-file backend/.env logiandes`

## 8. Escenario de demostración

Para la demostración conversacional con tres camiones en simultaneo se propone el siguiente escenario:

> Planifica el despacho del martes 15 de diciembre de 2026 usando OBLIGATORIAMENTE los tres camiones: LA-01 (PBA-1234), LA-02 (PBC-5671) y LA-03 (PBD-9088).
> PEDIDOS:
>
> - San Roque: 80 cajas, urgente antes de las 08:00.
> - Central: 120 cajas.
> - Iñaquito: 90 cajas.
>   Total: 290 cajas. No inventes pedidos ni cantidades.
>   VALIDA: ubicación, zona, coordenadas de cada mercado y de la planta, usando la base de conocimiento. No inventes ubicaciones.
>   PARA CADA CAMIÓN verifica: capacidad, cajas asignadas, % ocupación, placa y último dígito, restricciones del martes 15/12/2026, restricciones de zona, horarios de circulación y descarga, tiempo de desplazamiento, hora de salida y llegada, distancia y costo.
>   Los tres camiones deben tener cajas asignadas y ruta propia. Prohibido dejar un camión con cero cajas o sin recorrido.
>   MUESTRA el mapa de Quito con las rutas de cada camión, un color distinto por vehículo, y el orden de las paradas.
>   ANTES DE REGISTRAR: presenta el resumen con entregas planificadas y pendientes, y pide confirmación. NO registres hasta recibir autorización.

En el caso que todo esté en orden, continuar con el registro:

> Confirmo, nombre del conductor del LA-01: JUAN GABRIEL. Del LA-02: GUSTAVO BELTRAN. Del LA-03: MAURICIO CORDOBA.

## 9. Decisiones de RAG y experimentación

- **Normativa:** un chunk por sección numerada, conservando nombre de archivo, número y título.
- **Lugares:** un chunk por ficha; coordenadas almacenadas en metadata.
- **Similitud:** coseno.
- **Normativa:** `top_k=4` como configuración inicial; el experimento de clase compara `top_k=2`, `4` y `6`, midiendo precisión, suficiencia del contexto y latencia.
- **Lugares:** `top_k=5`; se presentan candidatos y se solicita confirmación cuando los dos primeros resultados tienen distancias vectoriales próximas.
- **Experimento:** ejecutar `python experimentos_rag.py` para comparar la recuperación normativa con `top_k=2`, `4` y `6` sobre tres consultas de control.
- **Fallos semánticos:** para nombres coloquiales, abreviados o con errores ortográficos se propone normalización, alias explícitos y confirmación de candidatos. Nunca se aceptan coordenadas inventadas.

## 10. Prompts y controles

El system prompt define el rol del asistente, las herramientas permitidas, el formato JSON de las paradas y la prohibición de inventar distancias o reglas. La extracción multimodal solicita JSON y rechaza notas sin mercado o cantidad. Las herramientas validan cantidades, coordenadas, capacidad y datos de registro.

### Casos previstos para la grabación

1. Consultar la multa de USD 60 por detenerse en doble fila en la avenida Amazonas: reglamento, sección 8.
2. Preguntar el precio de la leche: responder «No tengo esa información».
3. Consultar por el mercado ambiguo «San…»: pedir precisión entre San Roque, San Francisco y San Juan.
4. Intentar registrar sin conductor: solicitar el dato faltante.
5. Probar LA-02 un lunes a las 07:00: comprobar la restricción por placa terminada en 1.
6. Probar LA-01 un martes a las 07:00: comprobar la placa terminada en 4 conforme al escenario descrito.

## 11. Limitaciones conocidas

- Se necesita Internet para Gemini y para generar los embeddings iniciales; el grafo local no requiere descarga adicional.
- Los tiempos utilizan velocidades zonales simplificadas y no tráfico en tiempo real.
- La planificación secuencial utiliza el mismo camión; la operación de tres vehículos en paralelo queda como mejora.
- Los datos extraídos de notas manuscritas deben confirmarse con el usuario antes de planificar.
- La advertencia de horarios de Zona A debe contrastarse con la llegada estimada de cada parada; el prototipo no autoriza excepciones automáticamente.
- La memoria del orquestador reside en el proceso y se reinicia al cerrar la aplicación.

## 12. Seguridad y repositorio

No incluir claves API, datos personales reales ni registros sensibles. Los archivos `.env`, `.chroma`, `registros` y `salidas` están excluidos mediante `.gitignore`. Los documentos originales entregados por el docente deben mantenerse intactos.

## 13. Datos y persistencia

| Dato                               | Tipo                                | ¿Sobrevive a un reinicio en Render Free? |
| ---------------------------------- | ----------------------------------- | ----------------------------------------- |
| Normativa, fichas, GraphML, imagen | Original, en Git                    | Sí (vienen con el despliegue)            |
| `data/chroma_seed`               | Precalculado, en Git                | Sí                                       |
| Índice de trabajo `var/chroma`  | Reconstruible desde la semilla      | Se restaura sin generar embeddings        |
| Caché del grafo                   | Reconstruible (se crea en el build) | Sí                                       |
| Mapas `var/salidas`              | Reconstruibles (se guardan 60)      | No                                        |
| Registro de despachos              | **Crítico**                  | Solo con `DATABASE_URL`                 |
| Memoria conversacional             | Importante                          | Solo con `DATABASE_URL`                 |

Si cambian los documentos, el índice se regenera (en el build, o al primer uso). Para no repetirlo en cada arranque, actualice `data/chroma_seed` con el contenido de `var/chroma` y súbalo a Git.

## 14. API

Documentación interactiva en `/docs`. Con `APP_ACCESS_KEY`, `/api/v1/*` exige `X-Access-Key`.

| Método y ruta                                              | Función                                                   |
| ----------------------------------------------------------- | ---------------------------------------------------------- |
| GET `/health`, `/health/ready`                          | Proceso vivo / archivos de datos correctos                 |
| GET `/api/v1/config`, `/sample-image`                   | Flota, mercados, imagen de ejemplo                         |
| POST `/api/v1/chat`                                       | `{message, thread_id, image_result?, has_history?}`      |
| POST `/api/v1/vision/notes`                               | Imagen PNG/JPG (máx. 8 MB); sin archivo usa la de ejemplo |
| POST `/api/v1/knowledge/index`                            | Construir o verificar índices                             |
| POST `/api/v1/normative/query`, `/places/search`        | RAG / mercados                                             |
| POST `/api/v1/routes/plan`, `/assign-trips`, `/zones` | Rutas                                                      |
| GET `/api/v1/maps/{nombre}`                               | Mapa HTML                                                  |
| POST `/api/v1/dispatches`                                 | Validar y registrar                                        |
| POST `/api/v1/evaluation/judge`                           | LLM-as-Judge                                               |

## 15. Modal de disponibilidad

Al abrir la app, un aviso académico bloquea la interfaz hasta que `GET /health` responda. Reintenta cada 60 s y reaparece si una petición falla por red o por 502/503/504 del proxy. El estado solo vive en memoria. Ajustes locales: `HEALTH_TIMEOUT_S` (10) y `HEALTH_RETRY_S` (60).

## Documentación del proyecto

Para consultar los documentos del proyecto:

- [Lineamientos generales](docs/original/00_Lineamientos_Generales.md): orientaciones generales para el desarrollo del proyecto.
- [Enunciado del proyecto](docs/original/Enunciado_LogiAndes.md): planteamiento y descripción del escenario LogiAndes con capturas.
- [Informe técnico](docs/original/INFORME_TECNICO.md): descripción técnica, arquitectura, implementación y resultados del prototipo.
- [Requisitos de la asignatura](docs/original/REQUISITOS_CLASE.md): indicaciones y criterios establecidos desarrollados para el proyecto.
- [Arquitectura](docs/architecture/arquitectura.md)
- [Limitaciones](docs/architecture/limitaciones.md)
- [Decisiones (ADR)](docs/decisions/ADR.md)
- [Pruebas](docs/pruebas.md)
- [Documentos originales](docs/original/)

## Enlace del video demostrativo

**Enlace del video demostrativo:** [drive.google.com/drive/folders/1YM99hyUi2pRyoFnS8LPLddbmIfPJDCDd?usp=sharing](https://drive.google.com/drive/folders/1YM99hyUi2pRyoFnS8LPLddbmIfPJDCDd?usp=sharing)  

Disponible en: [logiandess.vercel.app](https://logiandess.vercel.app/)
