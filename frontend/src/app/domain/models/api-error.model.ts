/** Error de negocio devuelto por la API, con un mensaje apto para mostrar. */
export class ApiError extends Error {}

/** Extrae un mensaje legible de cualquier error capturado. */
export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Error inesperado.';
}
