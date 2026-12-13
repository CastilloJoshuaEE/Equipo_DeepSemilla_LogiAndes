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
10. [Ejecución de los servicios y verificación de observabilidad](#10-Ejecución-de-los-servicios-y-verificación-de-observabilidad)
11. [Conclusión](#11-conclusión)
12. [Enlace del video demostrativo](#12-enlace-del-video-demostrativo)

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

Los resultados cuantitativos —kilómetros, minutos, costos, latencia, precisión de recuperación y brecha frente al óptimo— deben obtenerse ejecutando el proyecto con la API key configurada. No se incorporan cifras simuladas como si fueran mediciones reales.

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

## 11. Conclusión

La solución integra RAG, agentes conversacionales, visión artificial y optimización de rutas en una arquitectura modular. El diseño permite auditar qué componente recupera normativa, qué componente identifica los lugares y qué herramienta calcula los recorridos. La separación de responsabilidades reduce el riesgo de respuestas geográficas o normativas inventadas.

## 12. Enlace del video demostrativo

**Enlace del video demostrativo:** [drive.google.com/drive/folders/1YM99hyUi2pRyoFnS8LPLddbmIfPJDCDd?usp=sharing](https://drive.google.com/drive/folders/1YM99hyUi2pRyoFnS8LPLddbmIfPJDCDd?usp=sharing)
