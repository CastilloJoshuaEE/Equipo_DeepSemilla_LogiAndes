# Decisiones de arquitectura

**ADR-1. Monolito modular hexagonal.** Un proceso basta. Hay puertos solo en las fronteras externas.

**ADR-2. Streamlit en Vercel mediante stlite.** Vercel no mantiene el servidor con WebSocket que
necesita `streamlit run`. stlite ejecuta la misma app en el navegador y evita reescribirla en otro
framework. Coste: primera carga lenta y dependencia de jsDelivr. Versión fijada: 1.14.0 (Streamlit 1.65).

**ADR-3. Grafo compacto.** El grafo completo de OSMnx no dejaba margen en 512 MB. En el build se
guarda un `DiGraph` con los mismos nodos y la arista más corta por par, y el nodo más cercano se
calcula con haversine en NumPy. Los planes de prueba son idénticos a los del código original.
El GraphML no se modifica. El mapa local puede dibujar otra geometría en calles paralelas.

**ADR-4. Índice Chroma versionado como semilla.** Se reutilizan los vectores ya calculados. La huella
MD5 original decide cuándo reindexar; además se guarda el modelo de embeddings.

**ADR-5. PostgreSQL opcional.** Sin `DATABASE_URL` se conserva el comportamiento original (TXT y
`InMemorySaver`). No se usa el PostgreSQL gratuito de Render porque caduca a los 30 días.

**ADR-6. Carga diferida y un solo worker.** LangChain, Chroma y Folium se importan al primer uso y
las planificaciones se ejecutan de una en una.

**ADR-7. Cambios de comportamiento deliberados.**
- El backend devuelve nombres de mapa, no rutas del servidor.
- Se escapa el nombre del mercado en los popups.
- Los mapas y avisos de error permanecen en el historial (antes `st.rerun()` los borraba).
- Se avisa si el servidor perdió la memoria de la conversación.
- Las variables del sistema tienen prioridad sobre `.env`.
- La ruta ya no se recalcula para dibujar el mapa multi-camión (mismo resultado).

**ADR-8. Excluido del paquete.** `.env`, cachés, `__pycache__`, mapas generados (`salidas/`) y los
segmentos antiguos de Chroma que la base ya no referencia.
