# DeepSemilla – LogiAndes

**Proyecto Final 2026 – Semillero de Inteligencia Artificial**
Asistente conversacional para planificación y optimización de despachos de productos lácteos en Quito.

## 1. Objetivo

Implementar un asistente con LangChain y Google Gemini que consulte las reglas internas de LogiAndes, identifique mercados a partir de lenguaje natural, planifique rutas sobre el grafo vial entregado y registre despachos con validación.

La empresa y sus reglas son ficticias. Los mercados y sus coordenadas proceden de las fichas del Geoportal de Quito incluidas por el docente; el grafo vial procede de OpenStreetMap.

## 2. Integrantes

- Castillo Merejildo Joshúa Javier
- Delgado Justin
- Empresa asignada: LogiAndes S.A. – Equipo 1

## 3. Arquitectura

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

### Agentes

1. **Normativa (RAG):** divide los dos documentos originales por secciones numeradas. Cada sección es un chunk independiente. Usa Gemini Embeddings y Chroma con distancia coseno. La respuesta se genera únicamente con los fragmentos recuperados y cita el archivo y sección.
2. **Lugares:** crea un documento por ficha de mercado. `LATITUD` y `LONGITUD` no se embeben; se guardan en metadata para alimentar la herramienta de rutas y el mapa.
3. **Rutas:** recibe mercados identificados, cantidades, urgencia, vehículo y hora. Obtiene nodos cercanos con `ox.distance.nearest_nodes`, calcula distancias mediante Dijkstra y resuelve el orden de visita con vecino más cercano + 2-opt. Cada viaje comienza y termina en la planta.
4. **Multimodal:** Gemini Vision extrae mercado, comerciante, producto, cajas, urgencia y fecha de la nota.
5. **Acción:** valida los ocho datos de la sección 10 de la política y solo entonces añade un registro JSON por línea al TXT.
6. **Orquestador:** `create_agent`, Gemini y `InMemorySaver`, usando `thread_id` para conservar el contexto entre turnos.

## 4. Algoritmo de rutas

El problema se modela como CVRP con una flota seleccionada y capacidad por viaje. La heurística:

1. Ordena pedidos por urgencia, pertenencia a Zona A y cantidad descendente, según la política.
2. Agrupa pedidos sin superar la capacidad del camión. Un pedido no se divide.
3. Construye la matriz de distancias entre planta y mercados con Dijkstra sobre el grafo `.graphml`.
4. Genera un orden inicial con vecino más cercano.
5. Aplica 2-opt para reducir kilómetros.
6. Calcula tiempos de circulación con las velocidades de planificación de la política, incorpora esperas para respetar ventanas de descarga de las zonas A/B y pico y placa, agrega tiempos de descarga (15 minutos + 1 minuto por cada 10 cajas), y calcula costos.

Costo: `km * 0.85 + horas_conductor * 6.50 + viajes * 12.00`.

La comparación exacta se calcula por permutación para el orden de cada viaje cuando hay hasta ocho paradas. La comparación informa kilómetros de la heurística, kilómetros óptimos y brecha porcentual. La herramienta siempre usa la heurística para el mapa y la planificación final.

**Alcance de la aproximación:** las longitudes y caminos se obtienen del grafo vial. Las velocidades se aproximan por zona de destino conforme a la política interna; no se dispone de velocidades históricas por tramo. El horario de descarga de Zona A y las restricciones de placa se presentan como advertencias que deben validarse antes de ejecutar el despacho. El cálculo no reemplaza la verificación operativa del jefe de logística. La política no define tiempo de recarga, por lo que el prototipo asume cero minutos entre viajes; esta hipótesis debe explicarse en la exposición.

## 5. Stack

- Python 3.10+
- LangChain 1.x (`create_agent`)
- Google Gemini `gemini-3.1-flash-lite`
- Google Embeddings `gemini-embedding-2-preview`
- ChromaDB (colecciones separadas, métrica coseno)
- OSMnx + NetworkX (Dijkstra)
- Folium (mapa HTML)
- Streamlit (interfaz)

## 6. Instalación

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

Crear `.env` copiando `.env.example` y configurar:

```env
GOOGLE_API_KEY=TU_CLAVE_DE_GOOGLE_AI_STUDIO
```

No subir `.env` al repositorio. La clave se obtiene en https://aistudio.google.com/apikey.

## 7. Ejecución

Desde la carpeta raíz:

```bash
streamlit run app.py
```

Primero, desde la barra lateral, seleccionar **Construir / verificar bases vectoriales**. Esto crea las colecciones Chroma persistentes. Luego usar las pestañas Asistente, Lectura de nota y Planificación directa.

Para una comprobación de terminal:

```bash
python -c "from src.knowledge import parse_place_fiches; print('Fichas:', len(parse_place_fiches()))"
```

## 8. Escenario de demostración en el asistente conversacional

Para la planificación, mantengamos confirmados los mercados San Roque, Mercado Central e Iñaquito. Respecto a Santa Clara, me refiero al mercado Santa Clara de Quito; si no se encuentra en la base de conocimiento, indícame qué dirección necesitas para identificarlo correctamente.

Autorizo dividir las 350 cajas en dos viajes con el camión LA-02, respetando su capacidad máxima de 200 cajas por viaje. Prioriza la entrega urgente de 80 cajas en San Roque antes de las 08:00 y organiza las demás entregas optimizando la distancia y el tiempo de recorrido.

La fecha de despacho será el 15/12/2026. Propón una hora de salida que permita cumplir con la entrega urgente.

Antes de autorizar el registro, necesito que revises y valides los resultados de la planificación. Recalcula y presenta un resumen corregido que distinga las entregas efectivamente planificadas de las que quedan pendientes. No registres todavía el despacho. Primero necesito validar los resultados y confirmar que se cumple la entrega

## 9. Decisiones de RAG y experimentación

- Normativa: chunk por sección numerada, conservando nombre de archivo, número y título.
- Lugares: un chunk por ficha; coordenadas en metadata.
- Similitud: coseno.
- `top_k` inicial de normativa: 4. Para el experimento de clase comparar `top_k=2`, `4` y `6`, registrar precisión de la sección recuperada, suficiencia del contexto y latencia.
- Lugares: `top_k=5`, devolver candidatos y preguntar cuando los dos primeros tengan distancias vectoriales próximas.
- Ejecutar `python experimentos_rag.py` para comparar recuperación normativa con `top_k=2`, `4` y `6` sobre tres consultas de control; registrar precisión, suficiencia y latencia observada.
- Caso de fallo: consultar por un nombre coloquial, abreviado o con error ortográfico. Mitigación propuesta: normalización de texto, alias explícitos y confirmación de candidatos; no aceptar coordenadas inventadas.

## 10. Prompts y controles

El system prompt establece rol, herramientas permitidas, formato JSON de paradas y prohibición de inventar distancias o reglas. La extracción multimodal solicita JSON y rechaza notas sin mercado o cantidad. Las herramientas validan cantidades, coordenadas, capacidad y datos de registro.

Casos a grabar:

1. Multa de USD 60 por detenerse en doble fila en la Av. Amazonas: reglamento, sección 8.
2. Precio de la leche: “No tengo esa información”.
3. Mercado ambiguo “San…”: pedir precisión entre San Roque, San Francisco y San Juan.
4. Registro sin conductor: devolver el dato faltante.
5. LA-02 un lunes a las 07:00: comprobar la restricción por placa terminada en 1.
6. LA-01 un martes a las 07:00: comprobar placa terminada en 4 conforme al escenario descrito.

## 11. Limitaciones conocidas

- Se requiere conexión a Internet para Gemini y la generación inicial de embeddings; el grafo local no requiere descarga adicional.
- El cálculo de tiempo usa velocidades zonales simplificadas y no tráfico en tiempo real.
- La planificación secuencial de viajes usa el mismo camión; la extensión de tres vehículos en paralelo queda como mejora.
- El modelo debe confirmar datos extraídos de notas manuscritas antes de planificar.
- La advertencia de horarios de Zona A debe contrastarse con la hora estimada de llegada de cada parada; el prototipo no autoriza automáticamente excepciones.
- La memoria del orquestador es en memoria del proceso; se reinicia al cerrar la aplicación.

## 12. Seguridad y repositorio

No incluir claves API, datos personales reales ni registros con información sensible. Los archivos `.env`, `.chroma`, `registros` y `salidas` están excluidos por `.gitignore`. Mantener intactos los documentos originales entregados por el docente.

## Normalización de respuestas Gemini

Gemini puede entregar el contenido de una respuesta como una lista de bloques que incluye texto y metadatos internos. El módulo `src/utils.py` extrae únicamente los bloques de texto antes de mostrarlos en Streamlit o devolverlos desde el agente RAG. Las firmas y los metadatos no se muestran al usuario.

### Mapa HTML y error 403 de OpenStreetMap

El mapa de despachos se genera sin teselas externas (`tiles=None`). Las calles de fondo se dibujan a partir del grafo GraphML local incluido en `datos_mapa/`. Por tanto, el HTML no solicita mosaicos al servidor público de teselas de OpenStreetMap y evita el bloqueo HTTP 403 por uso de ese servicio. Se conserva la atribución a OpenStreetMap. El archivo HTML sigue necesitando conexión a Internet para cargar las bibliotecas JavaScript/CSS de Folium/Leaflet desde sus CDN, pero no para descargar el fondo cartográfico.


## Experimentos de top_k y umbral de distancia

Ejecutado con `python experimentos_rag.py` sobre la colección de normativa.

### Precisión@k (consultas válidas)

| k | Precisión |
| - | ---------- |
| 2 | 4/4 (100%) |
| 4 | 4/4 (100%) |
| 6 | 4/4 (100%) |

**Decisión:** se elige `k=2` porque la precisión es la misma con los tres
valores y reduce el contexto enviado al LLM (menor costo y latencia).

### Consultas fuera de la base

| Consulta                                | Distancia top-1 | ¿Supera el umbral (0.3583)? |
| --------------------------------------- | --------------- | ---------------------------- |
| ¿Cuál es el precio de la leche?       | 0.4715          | Sí                          |
| ¿Cuántos empleados tiene LogiAndes?   | 0.2771          | No                           |
| ¿Cuál es el horario de la cafetería? | 0.4366          | Sí                          |

**Decisión:** se mantiene `MAX_DISTANCE = 0.75` en `answer_policy` porque el
umbral de distancia no distingue todas las consultas fuera de la base
(una de tres tiene distancia menor que el umbral sugerido de 0.3583). La
decisión final la toma el LLM del paso de generación, que sí distingue
cuando el contexto no responde a la pregunta.

**Limitación conocida:** la consulta sobre horarios recupera la sección 7 en
el top-1 cuando la esperada es la 4, aunque la 4 aparece en el top-2. Esto
sugiere que el embedding no distingue bien entre "horarios" y "vías prohibidas"
cuando ambas secciones mencionan "camión mediano" y "Centro Histórico". Se
mitiga con `k=2`, que ya trae la sección correcta en el top-2.
