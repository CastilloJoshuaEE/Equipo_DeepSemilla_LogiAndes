# Limitaciones conocidas

## Planes gratuitos (consultado el 26/12/2026)

- **Render Free** ([docs](https://render.com/docs/free)): se suspende tras 15 min sin tráfico y tarda
  cerca de 1 min en volver; disco efímero; 750 horas al mes; puede reiniciar en cualquier momento;
  512 MB de RAM y CPU muy reducida (0.1).
  - Memoria medida localmente: pico de unos 420 MB. El margen es pequeño y no se probó en Render.
  - Con 0.1 CPU, el primer chat y las planificaciones de 5-6 mercados (8 s en local) pueden tardar
    bastante más, incluso más de un minuto.
  - Phoenix no cabe: usarlo solo en local.
- **Vercel Hobby** ([docs](https://vercel.com/docs/plans/hobby)): solo uso personal no comercial.
- **Neon Free** ([planes](https://neon.com/docs/introduction/plans)): 1 GB y 100 CU-horas por
  proyecto; se suspende a los 5 min sin uso. La memoria de conversaciones crece: borrar las antiguas.
- **stlite:** la primera visita descarga Python y Streamlit (decenas de MB). Recargar la página
  inicia una conversación nueva, igual que en la versión original.

## Modelos de Gemini ([calendario](https://aistudio.google.com/docs/deprecations))

- `gemini-3.1-flash-lite` se apaga el **7/05/2027**; el reemplazo indicado es
  `gemini-3.5-flash-lite` (cambiar `LLM_MODEL` y volver a probar).
- `gemini-embedding-2-preview` ya se redirige a `gemini-embedding-2` desde el 6/11/2026. Si cambia
  `EMBEDDING_MODEL`, se reindexa.
