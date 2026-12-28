# Frontend LogiAndes (Angular 22)

Requisitos: Node.js 22.22.3 o superior (o 24.15 o superior).

    npm install
    npm start        # http://localhost:8501 (el backend debe estar en el puerto 8000)
    npm test         # pruebas unitarias (.spec.ts)
    npm run build    # genera dist/logiandes/browser
    npm run docs     # documentación con Compodoc en documentation/

## Capas (src/app)

- domain: modelos, reglas puras y el puerto LogiAndesGateway. No depende de las demás capas.
- application: casos de uso y estado (servicios con signals).
- infrastructure: adaptador HTTP e interceptor.
- presentation: componentes (.ts, .html, .css, .spec.ts).

La aplicación usa el puerto 8501 porque el backend ya lo permite en ALLOWED_ORIGINS.
La URL del backend se define con la variable BACKEND_URL.
En producción, agregue el dominio del frontend a ALLOWED_ORIGINS en el backend.
