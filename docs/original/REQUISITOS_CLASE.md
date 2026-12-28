# Documentación de requisitos de clase – DeepSemilla LogiAndes

## Índice

1. [Clase 1: ventana de contexto y selección de información](#1-clase-1-ventana-de-contexto-y-selección-de-información)
2. [Clase 2: temperatura, modelo y costo](#2-clase-2-temperatura-modelo-y-costo)
3. [Clase 3: prompt y Few-Shot](#3-clase-3-prompt-y-few-shot)
4. [Clase 4: experimento de fallo semántico](#4-clase-4-experimento-de-fallo-semántico)
5. [Clase 5: top_k y umbral de distancia](#5-clase-5-top_k-y-umbral-de-distancia)
6. [Comparación de la solución: heurística propia vs. exacto](#6-Comparación-de-la-solución-heurística-propia-vs-exacto)
7. [ Ejecución de los servicios y verificación de observabilidad](<# 7. Ejecución de los servicios y verificación de observabilidad>)

## 1. Clase 1: ventana de contexto y selección de información

Un modelo de lenguaje tiene una ventana de contexto limitada, medida en tokens. Un token no equivale necesariamente a una palabra; por ello, los tamaños de documentos deben compararse en tokens y no solo en bytes o palabras.

Los conteos de esta sección se obtuvieron con `python experimentos_tokens.py`. Cuando el contador de Gemini no estuvo disponible —`gemini-2.0-flash` devolvió `NotFound` en el entorno— el script utilizó una estimación de 3,5 caracteres por token.

### Tamaño de las fichas de mercados

El archivo `datos_mapa/fichas_mercados_quito.txt` contiene 51 fichas:

| Métrica                   |  Valor |
| -------------------------- | -----: |
| Bytes                      | 20 871 |
| Caracteres                 | 19 783 |
| Tokens medidos o estimados |  5 652 |

No se envían todas las fichas en cada consulta porque la mayoría no es relevante, aumenta el costo de entrada y añade latencia. En su lugar, se vectorizan una vez y se almacenan en ChromaDB. En cada consulta se recuperan únicamente los 2 a 5 fragmentos más relevantes, reduciendo el contexto a unos cientos de tokens.

### Tamaño del grafo vial

El archivo `datos_mapa/grafo_logiandes_drive.graphml` contiene la red vial de Quito:

| Métrica         |                           Valor |
| ---------------- | ------------------------------: |
| Tamaño          | 24 394 461 bytes (aprox. 24 MB) |
| Tokens estimados |     6 969 741 (casi 7 millones) |

El grafo no se envía al LLM. Se carga localmente con OSMnx y NetworkX, que calculan distancias mediante Dijkstra y permiten generar mapas con Folium. El modelo recibe únicamente los resultados calculados: kilómetros, minutos, costo y orden de paradas.

### Tamaño de la normativa

| Documento                               |      Caracteres | Tokens estimados |
| --------------------------------------- | --------------: | ---------------: |
| `01_Reglamento_Circulacion_Carga.txt` |           3 156 |              901 |
| `02_Politica_Despacho_y_Flota.txt`    |           2 561 |              731 |
| **Total**                         | **5 717** |  **1 632** |

Aunque la normativa cabe en modelos grandes, se utiliza RAG para recuperar solo las secciones pertinentes, reducir costos y evitar contexto innecesario.

### Referencia de ventanas de contexto

| Modelo                                 | Ventana indicada en el material |
| -------------------------------------- | ------------------------------: |
| Gemini 1.5 Flash                       |                1 048 576 tokens |
| Gemini 2.0 Flash                       |                1 048 576 tokens |
| GPT-4o                                 |                  128 000 tokens |
| Claude 3.5 Sonnet                      |                  200 000 tokens |
| Modelos locales pequeños (Gemma 3 1B) |                    8 192 tokens |

**Conclusión:** no enviar las fichas completas ni el grafo al LLM es una decisión de diseño basada en contexto, costo y latencia. El modelo recibe fragmentos recuperados por RAG o los resultados de la herramienta geográfica, no un prompt con todos los datos.

## 2. Clase 2: temperatura, modelo y costo

### Uso de `temperature=0`

El proyecto utiliza `temperature=0` en el orquestador y en los agentes de normativa, rutas y extracción multimodal. Las tareas requieren precisión y reproducibilidad: citar secciones, identificar mercados, respetar horarios y calcular costos. Una temperatura alta aumentaría la variabilidad y el riesgo de respuestas no sustentadas. En este escenario, la prioridad es la fidelidad a los datos, no la creatividad.

### Selección de `gemini-3.1-flash-lite`

El modelo seleccionado es `gemini-3.1-flash-lite` por cuatro motivos principales:

- **Costo:** se eligió por su bajo precio por token dentro de la familia Gemini.
- **Latencia:** los modelos ligeros favorecen respuestas rápidas en una interfaz conversacional.
- **Disponibilidad:** el nivel gratuito de Google AI Studio resulta adecuado para el proyecto académico, sujeto a sus condiciones vigentes.
- **Multimodalidad:** permite trabajar tanto con texto como con imágenes, evitando configurar modelos separados para normativa y lectura de notas.

### Estimación de costo por conversación

El material de clase utiliza los siguientes precios de pago por uso para el modelo:

| Concepto        | Precio por millón de tokens |
| --------------- | ---------------------------: |
| Entrada (input) |                     USD 0,10 |
| Salida (output) |                     USD 0,40 |

La conversación de referencia contempla cuatro llamadas: seleccionar mercados, calcular la ruta, consultar normativa y generar la respuesta final.

| Llamada             |  Input estimado | Output estimado |           Costo total |
| ------------------- | --------------: | --------------: | --------------------: |
| Buscar mercados     |           1 200 |             150 |           USD 0,00018 |
| Calcular ruta       |           1 800 |             200 |           USD 0,00026 |
| Consultar normativa |           2 500 |             250 |           USD 0,00035 |
| Respuesta final     |           3 200 |             400 |           USD 0,00048 |
| **Total**     | **8 700** | **1 000** | **USD 0,00127** |

Con estos supuestos, una conversación costaría aproximadamente USD 0,0013; mil conversaciones, USD 1,27; y diez mil, USD 12,70. Son estimaciones basadas en los tokens previstos, no mediciones de consumo real. Los precios pueden cambiar y deben verificarse en la página oficial: https://ai.google.dev/pricing.

El material compara esta estimación con `gemini-2.0-pro`, cuyo costo calculado sería USD 0,0158 por conversación (aproximadamente 12 veces más), y con `gemma3:1b` local, que no tendría costo por API, pero presentaría mayor latencia en CPU y menor calidad según las pruebas descritas en los talleres.

## 3. Clase 3: prompt y Few-Shot

El requisito contempla un system prompt con rol, reglas y formato, acompañado por un ejemplo de una línea; además, solicita tres ejemplos de interacción: normal, ambiguo y con datos faltantes.

### System prompt

```text
Eres el asistente de logística de LogiAndes S.A.
Coordina las herramientas de normativa, mercados, rutas y registro.

REGLAS:
- Nunca inventes distancias, coordenadas, costos, multas, horarios o reglas.
- Para normativa usa consultar_normativa y cita documento/seccion.
- Para notas de pedido usa leer_nota_pedido_de_prueba cuando el usuario indique
  que adjunta la imagen de prueba; verifica el resultado con el usuario.
- Para cada mercado usa buscar_mercados; si hay ambiguedad, pregunta antes
  de calcular.
- Para UN SOLO camion usa calcular_ruta_despacho.
- Para DOS O MAS camiones en la misma peticion usa calcular_rutas_multiples.
  Esta tool genera UN SOLO mapa con todas las rutas en colores distintos.
  No llames a calcular_ruta_despacho varias veces para varios camiones.
- REGLA CRITICA: si el usuario pide planificar con dos o mas camiones en la
  misma peticion, NUNCA llames a calcular_ruta_despacho. NUNCA generes un
  mapa por cada camion. SIEMPRE usa calcular_rutas_multiples, que genera
  un solo mapa con todas las rutas juntas. Si por error llamaste a
  calcular_ruta_despacho varias veces, detente, descarta esos resultados
  y vuelve a llamar a calcular_rutas_multiples.
- Si el usuario pide un mapa por separado para cada camion, usa
  calcular_ruta_despacho una vez por camion y avisa que se generan mapas
  individuales. Si no lo pide explicitamente, asume que quiere un solo mapa
  con todas las rutas.
- Pide los datos faltantes en varios turnos y conserva el contexto.
- Verifica capacidad, horarios, restricciones y advertencias que devuelve
  la tool.
- Antes de registrar pide confirmacion explicita y nombre del conductor.
- Registra solo con todos los campos obligatorios mediante registrar_despacho.
- Si no hay evidencia documental responde: No tengo esa informacion.
- No confundas reglas ficticias locales con normativa municipal real.
FORMATO PARA EXTRAER PARADAS (JSON):
{"mercado":"nombre oficial","cajas":80,"urgente":true,"lat":-0.219085,"lon":-78.521437}

Ejemplo: "San Roque, 80 cajas urgentes" -> objeto de parada con coordenadas
únicamente después de consultar buscar_mercados.
Habla en español claro y profesional.
```

El prompt contiene cuatro elementos: rol del asistente, reglas operativas, formato JSON de paradas y un ejemplo breve. Las coordenadas solo se incorporan después de consultar la herramienta de mercados.

### Few-Shot: ejemplos completos

#### Ejemplo 1. Solicitud normal

**Mensaje del usuario:**

> Planifica 80 cajas para San Roque, 120 para Central y 60 para Santa Clara. El camión es LA-02, la fecha es 2026-12-15 y la hora de salida es 05:15. La entrega de San Roque es urgente antes de las 08:00.

**JSON esperado, una vez confirmados los mercados en la base:**

```json
[
  {"mercado":"San Roque","cajas":80,"urgente":true,"lat":-0.219085,"lon":-78.521437},
  {"mercado":"Central","cajas":120,"urgente":false,"lat":-0.218500,"lon":-78.513200},
  {"mercado":"Santa Clara","cajas":60,"urgente":false,"lat":-0.213400,"lon":-78.507800}
]
```

**Comportamiento esperado:** consultar `buscar_mercados` para obtener los nombres y coordenadas oficiales, marcar San Roque como urgente y enviar las paradas, el camión y la fecha/hora a `calcular_ruta_despacho`. No se pregunta por datos que ya están presentes.

#### Ejemplo 2. Solicitud ambigua

**Mensaje del usuario:**

> Planifica 50 cajas para el mercado de San...

**Respuesta esperada:** no generar todavía el JSON. El agente debe preguntar cuál mercado corresponde entre los candidatos encontrados, por ejemplo:

- San Roque.
- San Francisco.
- San Juan.
- San Antonio de Pichincha.

**Comportamiento esperado:** solicitar confirmación antes de consultar coordenadas o calcular la ruta. No debe asumir qué mercado quiso decir el usuario.

#### Ejemplo 3. Dato obligatorio faltante

**Mensaje del usuario:**

> Planifica 50 cajas para San Roque. El camión es LA-02.

**Respuesta esperada:**

> Para calcular la ruta necesito la fecha y la hora de salida. Por ejemplo: 2026-12-15 05:15.

**Comportamiento esperado:** conservar el contexto y esperar la fecha y hora. El agente no debe inventarlas ni ejecutar el cálculo sin esos datos.

### Justificación

Los ejemplos cubren tres condiciones: solicitud completa, nombre ambiguo y dato obligatorio ausente. En todos los casos se aplica el mismo principio: no inventar datos; preguntar cuando exista ambigüedad o falte información, y calcular únicamente cuando los requisitos estén completos.

En el código, el ejemplo breve se mantiene en el system prompt de `src/agents.py`. Los ejemplos completos se documentan aquí para no aumentar innecesariamente el contexto enviado al modelo.

## 4. Clase 4: experimento de fallo semántico

El experimento se ejecutó con `python experimentos_semanticos.py` sobre la colección de lugares, compuesta por 51 fichas. Se evaluaron cinco consultas con abreviaturas, errores de escritura o nombres coloquiales.

| Consulta                    | Resultado esperado | Antes de la mitigación                         | Después de la mitigación                  |
| --------------------------- | ------------------ | ----------------------------------------------- | ------------------------------------------- |
| `Inaquito`                | Iñaquito          | Iñaquito (0.3310), Bellavista, Rumiñahui      | Iñaquito                                   |
| `Sta Clara`               | Santa Clara        | Santa Clara (0.4389), Santa Martha, San Antonio | Santa Clara, Santa Martha, San Antonio      |
| `San Roke`                | San Roque          | San Roque (0.3937), San Juan, San Antonio       | San Roque, San Juan, San Antonio            |
| `MERCADO CENTRAL`         | Central            | Central (0.2131), América, Arenas              | Central                                     |
| `el mercado de los monos` | Sin coincidencia   | Comité del Pueblo, El Calzado, Plaza Comercial | Resultados ambiguos; solicita confirmación |

### Resultados y mitigaciones

- La normalización de tildes y mayúsculas resuelve `Inaquito` y `MERCADO CENTRAL`.
- La búsqueda por prefijo permite tratar abreviaturas como `Sta Clara`.
- La búsqueda semántica reconoce el error leve de escritura `San Roke`.
- Para `el mercado de los monos`, el sistema solicita confirmación en vez de presentar un candidato como correcto.

Las mitigaciones implementadas incluyen:

- Normalización de tildes y eñe mediante `_norm()` en `src/agents.py`.
- Búsqueda por nombre completo antes de la búsqueda semántica.
- Búsqueda por prefijos incompletos, como `san` y `santa`, con solicitud de confirmación.
- Umbral `MAX_DISTANCE` para descartar resultados poco relevantes.
- Prohibición de inventar coordenadas; si no hay coincidencia fiable, se solicita confirmación o búsqueda manual.

**Limitación:** los embeddings siempre devuelven los fragmentos más cercanos, incluso si ninguno es realmente pertinente. Por ello, la consulta coloquial puede producir candidatos inadecuados. Como mejora futura se plantea un umbral más estricto o comprobar que el candidato comparta palabras relevantes con la consulta.

## 5. Clase 5: experimentos de `top_k` y umbral de distancia

El experimento se ejecutó con `python experimentos_rag.py` sobre la colección de normativa.

### Precisión@k en consultas válidas

| k |  Precisión |
| -: | ----------: |
| 2 | 4/4 (100 %) |
| 4 | 4/4 (100 %) |
| 6 | 4/4 (100 %) |

**Decisión:** se elige `k=2`, ya que los tres valores obtuvieron la misma precisión y recuperar menos fragmentos reduce el contexto enviado al LLM, así como el costo y la latencia.

### Consultas fuera de la base

| Consulta                                | Distancia top-1 | Evaluación frente a 0,3583 |
| --------------------------------------- | --------------: | --------------------------- |
| ¿Cuál es el precio de la leche?       |          0,4715 | Supera el umbral            |
| ¿Cuántos empleados tiene LogiAndes?   |          0,2771 | No supera el umbral         |
| ¿Cuál es el horario de la cafetería? |          0,4366 | Supera el umbral            |

**Decisión:** se mantiene `MAX_DISTANCE = 0.75` en `answer_policy`, porque el umbral alternativo de 0,3583 no separa correctamente todas las consultas fuera de la base: una de las tres queda por debajo. La decisión final se apoya también en el paso de generación del LLM, que debe reconocer cuándo el contexto recuperado no responde la pregunta.

**Limitación conocida:** para la consulta sobre horarios, la sección 7 aparece en top-1 aunque la sección esperada es la 4; esta última sí aparece en top-2. La similitud no distingue suficientemente entre referencias a horarios y vías prohibidas cuando ambas mencionan camiones medianos y el Centro Histórico. La configuración `k=2` permite recuperar también la sección correcta.

## 6. Comparación de la solución: heurística propia vs. exacto

Para validar la calidad de la solución que produce la *tool* `calcular_ruta_despacho`
(y `calculate_multiple_dispatches`), se compararon tres enfoques sobre el **mismo
grafo vial** y los **mismos datos de entrada**:

1. **Exacto por fuerza bruta** (`exact_order` + `comparar_con_exacto`): prueba todas
   las permutaciones dentro de cada viaje y todas las particiones entre viajes.
   Solo es viable con pocas paradas.
2. **Heurística propia** (`nearest_neighbor_order` + `two_opt`): vecino más cercano
   como solución inicial y 2-opt para mejorarla. Es la base que usa la tool cuando
   hay más de 6 paradas.
3. **Tool del proyecto** (`optimize_plan`): optimiza una clave lexicográfica que
   prioriza urgentes tardíos → exceso de cadena de frío → exceso de jornada →
   minutos totales → costo. Respeta ventanas horarias (Zona A 05:00–09:00 y
   20:00–22:00, Zona B sin pico), pico y placa por dígito de placa y capacidad.

### 6.1 Configuración de la prueba

| Parámetro             | Valor                                                                    |
| ---------------------- | ------------------------------------------------------------------------ |
| Camión                | LA-02 (capacidad 200 cajas, placa PBC-5671)                              |
| Fecha y hora de salida | Martes 15/12/2026 06:00                                                  |
| Paradas                | San Roque (80, urgente), Central (120), Santa Clara (60), Iñaquito (90) |
| Demanda total          | 350 cajas → 2 viajes                                                    |
| Grafo                  | `quito_drive.graphml` (red vial real de Quito)                         |
| Matriz de distancias   | Dijkstra sobre `length` (metros → km)                                 |
| Script                 | `comparar_heuristica.py` (raíz del proyecto)                          |

### 6.2 Comando de reproducción

```bash
python comparar_heuristica.py
```

### 6.3 Resultados obtenidos

Salida real de la ejecución:

```
========================================================================
Comparación heurística vs exacto vs tool — LA-02 — 2026-12-15 06:00:00
========================================================================

[1] Heurística NN + 2-opt (solo km)
    Viaje 1: ['Central', 'San Roque']  →  15.35 km
    Viaje 2: ['Iñaquito', 'Santa Clara']  →  24.88 km
    TOTAL: 40.23 km

[2] Exacto por viaje (mismo reparto)
    Viaje 1: 15.35 km
    Viaje 2: 24.88 km
    TOTAL: 40.23 km

[3] Tool (optimize_plan: ventanas + pico y placa + costo)
    Viaje 1: ['Central', 'San Roque']  →  15.35 km, 105 min
    Viaje 2: ['Santa Clara', 'Iñaquito']  →  24.96 km, 130 min
    TOTAL: 40.32 km, 235 min, USD 83.76
```

Tabla resumen:

| Método                            |    km |     Gap vs exacto | Minutos | Costo USD | Factible |
| ---------------------------------- | ----: | ----------------: | ------: | --------: | :------: |
| **Exacto (fuerza bruta)**    | 40.23 |            0.00 % |      — |        — |    ✅    |
| **Heurística NN + 2-opt**   | 40.23 |  **0.00 %** |      — |        — |    ✅    |
| **Tool (`optimize_plan`)** | 40.32 | **+0.21 %** |     235 |     83.76 |    ✅    |

> El exacto y la heurística se evalúan solo en km (no modelan ventanas horarias
> ni pico y placa), por eso no reportan minutos ni costo. La tool sí los reporta
> porque simula el viaje completo con `route_metrics`.

### 6.4 Interpretación

- **La heurística NN + 2-opt alcanza el óptimo exacto** en este caso (gap 0.00 %).
  Esto confirma que el 2-opt corrige eficazmente el sesgo del vecino más cercano
  cuando el número de paradas por viaje es pequeño (2 en cada viaje). El reparto
  voraz por capacidad (`assign_trips`) ya produce una partición óptima para estos
  datos.
- **La tool queda a +0.21 % del óptimo en km** (40.32 vs 40.23 km). La diferencia
  de 0.09 km se debe a que la tool **reordena las paradas para cumplir ventanas
  horarias**: en el Viaje 2 invierte `Iñaquito → Santa Clara` por
  `Santa Clara → Iñaquito`, porque Santa Clara pertenece a la Zona A (ventana
  05:00–09:00) y debe visitarse antes que Iñaquito (Zona B) para no violar la
  ventana. Ese reordenamiento cuesta 0.08 km pero evita una espera o una
  violación de ventana.
- **La tool es la única que reporta factibilidad operativa completa**: respeta
  Zona A, Zona B, pico y placa del martes (placa PBC-5671 termina en 1, que
  descansa los lunes según la regla `{0: {"1","2"}, ...}`), cadena de frío
  (≤ 4 h por viaje) y jornada (≤ 8 h acumuladas). El exacto y la heurística
  solo minimizan km y podrían producir planes infactibles.
- **Costo total de la tool**: USD 83.76 para 350 cajas en 2 viajes, equivalente
  a USD 0.239 por caja, dentro del rango esperado por la Política de Despacho
  (fijo USD 12 + USD 0.85/km + USD 6.50/h).

### 6.5 Conclusión de la comparación

La solución de la tool es **prácticamente óptima en km** (gap +0.21 %) y
**estrictamente superior en factibilidad operativa** frente al exacto y a la
heurística pura, porque incorpora las restricciones reales del Reglamento y la
Política de Despacho. El sobrecosto de 0.09 km es un precio marginal por cumplir
ventanas horarias, y se traduce en un plan ejecutable sin esperas ni
incumplimientos.

## 7. Ejecución de los servicios y verificación de observabilidad

Para ejecutar el proyecto con Phoenix y Streamlit, es necesario iniciar ambos servicios en terminales independientes, utilizando el mismo entorno virtual de Python.

1. **Iniciar el servidor Phoenix**

Abre una primera terminal en el directorio del proyecto y ejecuta:

phoenix serve

Espera hasta que el servidor esté disponible. Por defecto, la interfaz de observabilidad se encuentra en:

http://localhost:6006

2. **Iniciar la aplicación LogiAndes**

Abre una segunda terminal, activa el mismo entorno virtual utilizado para instalar las dependencias y ejecuta:

streamlit run app.py

Streamlit iniciará la aplicación y mostrará las direcciones de acceso local y de red.

3. **Generar y verificar las trazas**

Una vez iniciados ambos servicios:

Accede a LogiAndes desde la dirección local proporcionada por Streamlit.

Realiza una consulta en el asistente que active el flujo RAG.

Abre la interfaz de Phoenix en http://localhost:6006

Selecciona el proyecto logiandes-proyecto.

Comprueba que se registren las trazas correspondientes a las ejecuciones del agente, las llamadas al modelo de lenguaje y las herramientas utilizadas.

Esta integración permite observar el comportamiento interno del sistema, realizar el seguimiento de las ejecuciones y analizar las interacciones entre los componentes del flujo RAG.

**Paso 4. Evaluación de respuestas mediante LLM-as-Judge**

Como complemento a la observabilidad, se incorporó un mecanismo de evaluación automática mediante LLM-as-Judge. Este componente analiza las respuestas generadas por el agente utilizando cinco criterios:

**Completitud**: determina si la respuesta satisface los requerimientos de la consulta.

**Factualidad**: evalúa si la información proporcionada es correcta y está respaldada por el contexto disponible.

**Tono**: analiza si la respuesta mantiene una comunicación profesional y apropiada.

**Longitud**: comprueba si la extensión de la respuesta es adecuada para la solicitud.

**Justificación**: presenta una explicación de las puntuaciones asignadas.

La evaluación se ejecutó sobre un conjunto de 10 consultas de prueba relacionadas con las funcionalidades y el dominio de LogiAndes.

![1797129736436](image/INFORME_TECNICO/1797129736436.png)

![1797129672395](image/INFORME_TECNICO/1797129672395.png)

![1797130018540](image/INFORME_TECNICO/1797130018540.png)
