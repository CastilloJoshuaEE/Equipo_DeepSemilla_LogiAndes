/** Añade la clave de acceso, detecta la caída del servidor y traduce los errores. */
import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, from, switchMap, throwError } from 'rxjs';
import { ServerGateService } from '../../application/server-gate.service';
import { SessionService } from '../../application/session.service';
import { ApiError } from '../../domain/models/api-error.model';

/** El cuerpo del error puede llegar como objeto, texto o Blob según la petición. */
async function readBody(body: unknown): Promise<{ detail?: unknown } | null> {
  try {
    if (body instanceof Blob) return JSON.parse(await body.text());
    if (typeof body === 'string') return JSON.parse(body);
    return body as { detail?: unknown } | null;
  } catch {
    return null;
  }
}

export const apiInterceptor: HttpInterceptorFn = (request, next) => {
  // La comprobación de salud no lleva clave ni reabre el modal.
  if (request.url.endsWith('/health')) return next(request);

  const session = inject(SessionService);
  const gate = inject(ServerGateService);
  const key = session.accessKey();
  const authorized = key ? request.clone({ setHeaders: { 'X-Access-Key': key } }) : request;

  return next(authorized).pipe(
    catchError((error: HttpErrorResponse) =>
      from(readBody(error.error)).pipe(
        switchMap((body) => {
          const detail = body?.detail;
          // Sin respuesta, o 502/503/504 del proxy (sin "detail"): servidor caído.
          const down = error.status === 0 || ([502, 503, 504].includes(error.status) && detail === undefined);
          if (down) {
            gate.trip();
            return throwError(() => new ApiError('No hay conexión con el servidor.'));
          }
          const message = typeof detail === 'string'
            ? detail
            : detail === undefined ? `Error ${error.status} del backend.` : 'Datos de entrada inválidos.';
          return throwError(() => new ApiError(message));
        }),
      ),
    ),
  );
};
