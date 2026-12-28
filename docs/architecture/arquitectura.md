# Arquitectura implementada

Un solo proceso backend (monolito modular) y un frontend estático.

## Capas

```mermaid
flowchart TD
    P["presentation: api/routes, schemas"] --> A["application: use_cases, ports"]
    A --> D["domain: routes, locations, normative, multimodal, audit"]
    I["infrastructure: adapters, config"] -.implementa puertos.-> A
    I --> D
    C["container.py (composición)"] --> A
    C --> I
    P --> D
```

El dominio solo usa la biblioteca estándar y `shared`; `tests/test_architecture.py` lo verifica,
además de la dirección de dependencias y la ausencia de ciclos.

## Hexagonal (puertos y adaptadores)

```mermaid
flowchart LR
    REST["API REST"] --> UC
    TOOLS["Herramientas LangChain"] --> UC
    subgraph N["Núcleo"]
      UC["Casos de uso + dominio"]
    end
    UC --> P1[[RoadNetworkPort]] --> A1["NetworkX / GraphML"]
    UC --> P2[[MapRendererPort]] --> A2["Folium"]
    UC --> P3[[VectorStorePort]] --> A3["ChromaDB + Gemini Embeddings"]
    UC --> P4[[LanguageModelPort]] --> A4["Gemini texto y visión"]
    UC --> P5[[AuditLogPort]] --> A5["JSONL o PostgreSQL"]
    UC --> P6[[AgentPort]] --> A6["create_agent + checkpointer"]
```

## C4: contenedores

```mermaid
flowchart TB
    U(["Operador logístico"])
    V["Vercel: sitio estático\nStreamlit en el navegador (stlite + Pyodide)"]
    R["Render: API FastAPI\nPython 3.12, 1 worker"]
    F[("Archivos del despliegue:\nnormativa, fichas, GraphML, índice")]
    G["Gemini API"]
    DB[("Neon PostgreSQL (opcional)")]
    CDN["jsDelivr (stlite, Pyodide)"]
    OSM["Teselas OpenStreetMap"]
    U --> V
    V -->|"HTTPS JSON + CORS"| R
    V --> CDN
    V --> OSM
    R --> F
    R --> G
    R --> DB
```

## Comunicación frontend–backend

```mermaid
sequenceDiagram
    participant N as Navegador (stlite)
    participant A as API (Render)
    participant M as Gemini
    N->>A: GET /health (reintenta mientras despierta)
    N->>A: GET /api/v1/config
    opt Hay imagen
        N->>A: POST /api/v1/vision/notes
        A->>M: imagen + prompt
    end
    N->>A: POST /api/v1/chat (thread_id)
    A->>M: agente
    M-->>A: llamada a herramienta
    A->>A: caso de uso (lugares, rutas, registro, RAG)
    A->>M: resultado
    A-->>N: respuesta + nombres de mapas
    N->>A: GET /api/v1/maps/{nombre}
```

## Pipelines

```mermaid
flowchart LR
    subgraph RAG
      q[Pregunta] --> r[Recuperar top 4] --> f[Filtrar ≤ 0.75] --> g[Generar con citas]
    end
    subgraph Rutas
      s[Validar] --> m[Matriz Dijkstra] --> o[Repartos y órdenes] --> w[Ventanas y pico y placa] --> h[Mapa]
    end
    subgraph Visión
      i[Imagen] --> v[Gemini Vision] --> j[Extraer JSON] --> k[Validar contra fichas]
    end
```
