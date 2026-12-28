# Informe técnico – DeepSemilla LogiAndes

## Índice

1. [Introducción](#1-introducción)
2. [Objetivo general](#2-objetivo-general)
3. [Objetivos específicos](#3-objetivos-específicos)
4. [Diseño de la solución](#4-diseño-de-la-solución)
5. [Modelo de optimización](#5-modelo-de-optimización)
6. [Costos](#6-costos)
7. [Validación](#7-validación)
8. [Normalización de respuestas Gemini](#8-normalización-de-respuestas-gemini)
9. [Mapas de despacho](#9-mapas-de-despacho)
10. [Ejecución de los servicios y verificación de observabilidad](#10-ejecución-de-los-servicios-y-verificación-de-observabilidad)
11. [Resultados experimentales](#11-resultados-experimentales)
12. [Conclusión](#12-conclusión)
13. [Enlace del video demostrativo](#13-enlace-del-video-demostrativo)

## 1. Introducción

LogiAndes S.A. requiere apoyar la distribución de productos lácteos desde su planta, ubicada junto al Mercado Quito Sur, hacia mercados del Distrito Metropolitano de Quito. La planificación debe considerar pedidos, capacidad de flota, horarios internos, restricciones de circulación, cadena de frío y costos.

El proyecto implementa un asistente conversacional basado en agentes especializados. El lenguaje natural se utiliza para interpretar solicitudes y coordinar herramientas; los cálculos geográficos y de optimización se ejecutan mediante algoritmos deterministas sobre el grafo vial suministrado.

## 2. Objetivo general

Desarrollar un asistente conversacional que consulte la documentación interna de LogiAndes, identifique mercados, optimice despachos mediante CVRP sobre el grafo de calles de Quito, interprete notas de pedido y registre operaciones validadas.

## 3. Objetivos específicos

- Implementar un agente RAG para normativa y otro para fichas geográficas.
- Mantener las coordenadas geográficas en metadata y no en el texto embebido.
- Calcular distancias reales de red con Dijkstra.
- Distribuir pedidos por capacidad y ordenar paradas mediante una heurística TSP.
- Interpretar notas con Gemini Vision.
- Validar los datos obligatorios antes del registro.

## 4. Diseño de la solución

La arquitectura separa la recuperación documental de la optimización geográfica. Chroma responde preguntas semánticas; NetworkX calcula caminos de menor longitud. Esta separación evita que el modelo generativo estime distancias o invente coordenadas.

## 5. Modelo de optimización

La demanda de cada mercado se representa como una parada con cantidad de cajas. Cada viaje comienza y termina en la planta y cumple la capacidad del camión. Los pedidos se asignan a viajes según urgencia, zona A y cantidad descendente. Para cada viaje, vecino más cercano produce una ruta inicial y 2-opt intenta reducir su longitud.

La matriz de distancias se calcula con Dijkstra sobre el grafo de OpenStreetMap entregado. Para evaluar la heurística se calcula, en escenarios pequeños, la mejor permutación exacta del orden de las paradas.

## 6. Costos

La política establece USD 0,85 por kilómetro, USD 6,50 por hora de conductor y USD 12,00 fijos por viaje. Por tanto:

**Costo total = (km × 0,85) + (horas × 6,50) + (número de viajes × 12,00).**

El tiempo de descarga de cada mercado es de 15 minutos más un minuto por cada diez cajas entregadas.

## 7. Validación

La herramienta rechaza cantidades no positivas, mercados sin coordenadas, pedidos superiores a la capacidad del camión y datos incompletos. El registro exige fecha, camión, conductor, mercados en orden, cajas por mercado, kilómetros, duración y costo.

Los resultados cuantitativos —kilómetros, minutos, costos, latencia, precisión de recuperación y brecha frente al óptimo— se obtuvieron ejecutando los experimentos incluidos en `backend/scripts/experiments/`. No se incorporan cifras simuladas como si fueran mediciones reales.

## 8. Normalización de respuestas Gemini

Gemini puede devolver el contenido como una lista de bloques que incluye texto y metadatos internos. El módulo `src/utils.py` extrae únicamente los bloques de texto antes de mostrarlos en Streamlit o devolverlos desde el agente RAG. Las firmas y los metadatos internos no se muestran al usuario.

## 9. Mapas de despacho

Cada planificación genera dos mapas HTML en `salidas/`. Ambos representan las mismas rutas, paradas y planta, pero utilizan fondos distintos:

- **Mapa OpenStreetMap:** se guarda con un nombre como `mapa_despacho_osm_<sufijo>.html`. Se muestra dentro de la aplicación, en la pestaña de planificación directa y en el chat. Utiliza teselas públicas de OpenStreetMap y requiere Internet para visualizar las calles.
- **Mapa local sin OpenStreetMap:** se guarda como `mapa_despacho_<sufijo>.html` y se descarga mediante el botón **Descargar mapa HTML (sin OpenStreetMap)**. Dibuja las calles desde el grafo local de `datos_mapa/`, funciona sin conexión y evita depender del servidor de teselas externo.

Ambos archivos se generan en la misma llamada a `make_map`. Si falla el mapa OSM, se intenta mostrar el mapa local; si falla el local, se intenta el mapa OSM. Si ambos fallan, la aplicación muestra igualmente el JSON con viajes, kilómetros, minutos y costos, e informa que no pudo generar el mapa.

Cada planificación utiliza un sufijo aleatorio de ocho caracteres generado mediante `uuid.uuid4().hex[:8]`. Así se evita sobrescribir mapas anteriores y se conserva el mapa correspondiente a cada mensaje del historial del chat.

## 10. Ejecución de los servicios y verificación de observabilidad

Para ejecutar el proyecto con Phoenix y Streamlit, es necesario iniciar ambos servicios en terminales independientes, utilizando el mismo entorno virtual de Python.

### 1. Iniciar el servidor Phoenix

Abre una primera terminal en el directorio del proyecto y ejecuta:

```bash
phoenix serve
```

Espera hasta que el servidor esté disponible. Por defecto, la interfaz de observabilidad se encuentra en:

```
http://localhost:6006
```

### 2. Iniciar la aplicación LogiAndes

Abre una segunda terminal, activa el mismo entorno virtual utilizado para instalar las dependencias y ejecuta:

```bash
streamlit run app.py
```

Streamlit iniciará la aplicación y mostrará las direcciones de acceso local y de red.

### 3. Generar y verificar las trazas

Una vez iniciados ambos servicios:

1. Accede a LogiAndes desde la dirección local proporcionada por Streamlit.
2. Realiza una consulta en el asistente que active el flujo RAG.
3. Abre la interfaz de Phoenix en `http://localhost:6006`.
4. Selecciona el proyecto `logiandes-proyecto`.
5. Comprueba que se registren las trazas correspondientes a las ejecuciones del agente, las llamadas al modelo de lenguaje y las herramientas utilizadas.

Esta integración permite observar el comportamiento interno del sistema, realizar el seguimiento de las ejecuciones y analizar las interacciones entre los componentes del flujo RAG.

### Paso 4. Evaluación de respuestas mediante LLM-as-Judge

Como complemento a la observabilidad, se incorporó un mecanismo de evaluación automática mediante LLM-as-Judge. Este componente analiza las respuestas generadas por el agente utilizando cinco criterios:

- **Completitud:** determina si la respuesta satisface los requerimientos de la consulta.
- **Factualidad:** evalúa si la información proporcionada es correcta y está respaldada por el contexto disponible.
- **Tono:** analiza si la respuesta mantiene una comunicación profesional y apropiada.
- **Longitud:** comprueba si la extensión de la respuesta es adecuada para la solicitud.
- **Justificación:** presenta una explicación de las puntuaciones asignadas.

La evaluación se ejecutó sobre un conjunto de 10 consultas de prueba relacionadas con las funcionalidades y el dominio de LogiAndes.

![1797129736436](image/INFORME_TECNICO/1797129736436.png)

![1797129672395](image/INFORME_TECNICO/1797129672395.png)

![1797130018540](image/INFORME_TECNICO/1797130018540.png)

## 11. Resultados experimentales

Los experimentos se ejecutaron desde `backend/scripts/experiments/` con el entorno virtual del proyecto. A continuación se presentan los resultados reales obtenidos.

### 11.1 Comparación heurística vs. exacto vs. herramienta

Escenario: camión **LA-02**, fecha **2026-12-15 06:00:00**.

| Método                  | km    | Gap vs. exacto |
| ------------------------ | ----- | -------------- |
| Exacto (fuerza bruta)    | 40.23 | +0.00 %        |
| Heurística NN + 2-opt   | 40.23 | +0.00 %        |
| Tool (`optimize_plan`) | 40.32 | +0.21 %        |

Detalle por viaje:

- **Heurística NN + 2-opt (solo km):**
  - Viaje 1: `['Central', 'San Roque']` → 15.35 km
  - Viaje 2: `['Iñaquito', 'Santa Clara']` → 24.88 km
  - **Total: 40.23 km**
- **Exacto por viaje (mismo reparto):**
  - Viaje 1: 15.35 km
  - Viaje 2: 24.88 km
  - **Total: 40.23 km**
- **Tool (`optimize_plan`: ventanas + pico y placa + costo):**
  - Viaje 1: `['Central', 'San Roque']` → 15.35 km, 105 min
  - Viaje 2: `['Santa Clara', 'Iñaquito']` → 24.96 km, 130 min
  - **Total: 40.32 km, 235 min, USD 83.76**

**Nota:** la herramienta puede superar al exacto en km porque respeta ventanas horarias (Zona A 05:00–09:00 y 20:00–22:00), pico y placa y cadena de frío; el exacto solo minimiza km. La diferencia de 0.09 km (+0.21 %) es el costo de respetar esas restricciones.

### 11.2 Experimento `top_k` — Precisión@k sobre normativa

Se evaluaron 4 consultas válidas con `k = 2, 4, 6`:

| Consulta                                | k=2         | k=4         | k=6         |
| --------------------------------------- | ----------- | ----------- | ----------- |
| Multa por detenerse en doble fila       | ✓ (sec. 8) | ✓ (sec. 8) | ✓ (sec. 8) |
| Horario de camión mediano en el Centro | ✓ (sec. 4) | ✓ (sec. 4) | ✓ (sec. 4) |
| Camión con placa restringida           | ✓ (sec. 5) | ✓ (sec. 5) | ✓ (sec. 5) |
| Velocidad de planificación en Zona A   | ✓ (sec. 6) | ✓ (sec. 6) | ✓ (sec. 6) |

**Resumen — Precisión@k (solo consultas válidas):**

- k=2: 4/4 consultas con la sección correcta (100 %)
- k=4: 4/4 consultas con la sección correcta (100 %)
- k=6: 4/4 consultas con la sección correcta (100 %)

**Decisión de k:** los tres valores de k dan la misma precisión. Se elige **k=2** porque reduce el contexto enviado al LLM (menor costo y latencia).

**Consultas fuera de la base:**

- Distancia máxima en consultas válidas: **0.3083**
- Umbral sugerido (máx + 0.05): **0.3583**

| Consulta                                | Sec. top-1 | Dist. top-1 | Aceptable |
| --------------------------------------- | ---------- | ----------- | --------- |
| ¿Cuál es el precio de la leche?       | 7          | 0.4715      | SÍ       |
| ¿Cuántos empleados tiene LogiAndes?   | 2          | 0.2771      | NO        |
| ¿Cuál es el horario de la cafetería? | 4          | 0.4366      | SÍ       |

**Lectura:** el retrieval distingue bien dos de las tres consultas fuera de la base (distancia > 0.3583). Para "¿Cuántos empleados tiene LogiAndes?" el retrieval trae un chunk que se parece demasiado a una consulta válida (0.2771 ≤ 0.3583). Por eso el umbral de distancia no es suficiente para este corpus y se delega la decisión final al LLM con `MAX_DISTANCE=0.75`.

### 11.3 Experimento de fallo semántico — Búsqueda de mercados

Base: **51 mercados**. Se probaron 5 consultas con problemas típicos de escritura:

| Consulta                    | Nombre oficial esperado    | Tipo de problema   | Veredicto                                                                   |
| --------------------------- | -------------------------- | ------------------ | --------------------------------------------------------------------------- |
| `Inaquito`                | Iñaquito                  | sin tilde          | CORRECTO: la mitigación resolvió la consulta                              |
| `Sta Clara`               | Santa Clara                | abreviatura        | CORRECTO: la mitigación resolvió la consulta                              |
| `San Roke`                | San Roque                  | error de escritura | CORRECTO: la mitigación resolvió la consulta                              |
| `MERCADO CENTRAL`         | Central                    | mayúsculas        | CORRECTO: la mitigación resolvió la consulta                              |
| `el mercado de los monos` | (sin coincidencia directa) | nombre popular     | REVISAR: el sistema devolvió algo en lugar de "No se encontraron mercados" |

**Conclusiones del experimento:**

- La normalización de tildes resuelve `Inaquito` → `Iñaquito`.
- Las abreviaturas como `Sta Clara` requieren expansión explícita (`Sta` → `Santa`, `Sto` → `Santo`).
- Los errores de escritura como `San Roke` no se resuelven con normalización; requieren un umbral de similitud más permisivo o un diccionario de alias.
- Los nombres populares sin coincidencia (`el mercado de los monos`) deben devolver "No se encontraron mercados" en lugar de inventar una respuesta.

**Mitigación aplicada en el proyecto:**

- Normalización de tildes y eñe en `_norm()` de `src/agents.py`.
- Búsqueda por nombre completo antes de la semántica.
- Búsqueda por prefijo incompleto (`san`, `santa`) con lista de candidatos y pregunta al usuario.
- Umbral `MAX_DISTANCE` para descartar resultados poco relevantes.
- El agente nunca inventa coordenadas: si no encuentra el mercado, pide al usuario que confirme o lo derive a la búsqueda manual.

### 11.4 Experimento de tokens — Clase 1

Modelo LLM del proyecto: **gemini-3.1-flash-lite**. Modelo para `count_tokens`: **gemini-2.0-flash**. API key configurada: **sí**.

| Recurso                                             | Bytes      | Caracteres | Tokens                     |
| --------------------------------------------------- | ---------- | ---------- | -------------------------- |
| Fichas de mercados (`fichas_mercados_quito.txt`)  | 20,871     | 19,783     | 5,652 (estimado)           |
| Grafo vial (`grafo_logiandes_drive.graphml`)      | 24,394,461 | —         | 6,969,741 (estimado)       |
| Normativa (`01_Reglamento_Circulacion_Carga.txt`) | —         | 3,156      | 901 (estimado)             |
| Normativa (`02_Politica_Despacho_y_Flota.txt`)    | —         | 2,561      | 731 (estimado)             |
| **Total normativa**                           | —         | —         | **1,632 (estimado)** |

> Nota: el contador de `gemini-2.0-flash` falló con `NotFound`, por lo que los tokens se estimaron con 3.5 chars/token. Para el grafo vial se usó una muestra de 100,000 caracteres (28,571 tokens) y se extrapoló al total.

**Comparación con ventanas de contexto típicas:**

| Modelo                                 | Ventana de contexto |
| -------------------------------------- | ------------------- |
| Gemini 1.5 Flash                       | 1,048,576 tokens    |
| Gemini 2.0 Flash                       | 1,048,576 tokens    |
| GPT-4o                                 | 128,000 tokens      |
| Claude 3.5 Sonnet                      | 200,000 tokens      |
| Modelos locales pequeños (Gemma 3 1B) | 8,192 tokens        |

**Conclusión:**

- Las fichas y el grafo **no se envían completos al LLM** porque superan la ventana de contexto de cualquier modelo, o porque consumirían una cantidad enorme de tokens por consulta.
- En su lugar se usa **RAG**: se vectorizan los documentos, se recuperan solo los chunks relevantes (`top_k=2` a `4`) y se envía al LLM solo ese contexto pequeño.

## 12. Conclusión

La solución integra RAG, agentes conversacionales, visión artificial y optimización de rutas en una arquitectura modular. El diseño permite auditar qué componente recupera normativa, qué componente identifica los lugares y qué herramienta calcula los recorridos. La separación de responsabilidades reduce el riesgo de respuestas geográficas o normativas inventadas.

Los experimentos confirman que:

- La heurística NN + 2-opt iguala al óptimo exacto en el escenario evaluado (40.23 km, gap 0.00 %).
- La herramienta `optimize_plan` respeta restricciones operativas con un costo mínimo en km (+0.21 %).
- `top_k=2` es suficiente para normativa (100 % de precisión) y reduce costo y latencia.
- La normalización de texto resuelve la mayoría de fallos semánticos; los nombres populares sin coincidencia siguen siendo un caso a revisar.
- El uso de RAG es imprescindible: el grafo vial completo (~7 M tokens) excede cualquier ventana de contexto razonable.

## 13. Enlace del video demostrativo

**Enlace del video demostrativo:** [drive.google.com/drive/folders/1YM99hyUi2pRyoFnS8LPLddbmIfPJDCDd?usp=sharing](https://drive.google.com/drive/folders/1YM99hyUi2pRyoFnS8LPLddbmIfPJDCDd?usp=sharing)
