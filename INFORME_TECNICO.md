# Informe técnico – DeepSemilla LogiAndes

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
- Presentar resultados en un mapa Folium.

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

## 8. Evaluación pendiente de ejecución

Los resultados cuantitativos —kilómetros, minutos, costos, latencia, precisión de recuperación y brecha frente al óptimo— deben obtenerse ejecutando el proyecto con la API key configurada. No se incorporan cifras simuladas como si fueran mediciones reales.

## 9. Conclusión

La solución integra RAG, agentes conversacionales, visión artificial y optimización de rutas en una arquitectura modular. El diseño permite auditar qué componente recupera normativa, qué componente identifica los lugares y qué herramienta calcula los recorridos. La separación de responsabilidades reduce el riesgo de respuestas geográficas o normativas inventadas.
