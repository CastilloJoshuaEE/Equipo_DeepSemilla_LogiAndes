

# Resultados de pruebas

**Fecha:** 26/12/2026
**Entorno:** Linux local (ejecución real en Windows con Python 3.13.7)

---

## Cómo ejecutar las pruebas

Desde la terminal (CMD de Windows), ubícate en la raíz del proyecto y entra a `backend`:

```cmd
D:\Users\Usuario\Documents\CURSOS\semillero IA de netlife\PROYECTO FINAL\LOGIANDES>cd backend

D:\Users\Usuario\Documents\CURSOS\semillero IA de netlife\PROYECTO FINAL\LOGIANDES\backend>pytest
```

Salida esperada:

```text
================================================= test session starts =================================================
platform win32 -- Python 3.13.7, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\Users\Usuario\Documents\CURSOS\semillero IA de netlife\PROYECTO FINAL\LOGIANDES\backend
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.11.0, arize-phoenix-client-4.0.0, langsmith-0.16.12
collected 23 items

tests\test_ai_pipelines.py .....                                                                                 [ 21%]
tests\test_api.py .......                                                                                        [ 52%]
tests\test_architecture.py ....                                                                                  [ 69%]
tests\test_controls.py .......                                                                                   [100%]

=========================================== 23 passed in 114.81s (0:01:54) ============================================
```

---

## Pruebas ejecutadas (reales, sin Gemini)

- `pytest`: **23 pruebas superadas** (incluye las 7 originales adaptadas).
- **Planes CVRP** (3 camiones y 4 paradas) idénticos a los del código original.
- **Arquitectura:** dominio sin frameworks, dependencias hacia dentro, sin ciclos.
- **Instalación limpia** con `requirements.txt`, build y API respondiendo.
- **Índice semilla** reutilizado sin generar embeddings (20 fragmentos, 51 fichas).
- **PostgreSQL local:** memoria y registro conservados entre dos procesos.
- **CORS, clave de acceso, errores** 400/401/404/415/503.
- **Navegador (Chromium) con stlite:** carga, chat, adjunto, lectura de nota, planificación y pruebas de control.
- **Visita guiada** en stlite y con `streamlit run`.

---

## Pruebas simuladas (Gemini sustituido por dobles)

- Conversación, herramientas, memoria, visión, RAG y búsqueda semántica.
- Con embeddings simulados, el botón **"Consultar normativa"** no puede dar la multa correcta.

---

## Resumen

| Tipo                         | Resultado                                                                 |
| ---------------------------- | ------------------------------------------------------------------------- |
| Reales (sin Gemini)          | 23/23 superadas                                                           |
| Simuladas (dobles de Gemini) | Conversación, herramientas, memoria, visión, RAG y búsqueda semántica |

> **Nota:** Las pruebas simuladas sustituyen a Gemini por dobles para poder validar el flujo completo sin depender de la API externa. Con embeddings simulados, la consulta de normativa no devuelve la multa correcta.

## Pendientes (requieren credenciales o servicios externos)

- Calidad de respuestas, RAG, búsqueda semántica y visión con una clave real.
- LLM-as-Judge y Phoenix.
- Construcción de la imagen Docker y ejecución de `INICIAR_WINDOWS.bat`.
- Los scripts de `scripts/experiments/`.
