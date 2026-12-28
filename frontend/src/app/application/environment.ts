/** Único punto donde se lee la configuración del entorno (generada en public/env.js). */
import { InjectionToken } from '@angular/core';

export interface Environment { backendUrl: string; healthTimeoutS: number; retryS: number; }

export const ENVIRONMENT = new InjectionToken<Environment>('ENVIRONMENT', {
  providedIn: 'root',
  factory: () => ({
    backendUrl: 'http://localhost:8000',
    healthTimeoutS: 10,
    retryS: 60,
    ...(globalThis as { __env?: Partial<Environment> }).__env,
  }),
});
