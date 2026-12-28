/** Configuración raíz: HTTP, interceptor y enlace entre el puerto y su adaptador. */
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { ApplicationConfig, provideBrowserGlobalErrorListeners } from '@angular/core';
import { LogiAndesGateway } from './domain/ports/logiandes.gateway';
import { apiInterceptor } from './infrastructure/http/api.interceptor';
import { LogiAndesApiService } from './infrastructure/http/logiandes-api.service';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideHttpClient(withInterceptors([apiInterceptor])),
    { provide: LogiAndesGateway, useExisting: LogiAndesApiService },
  ],
};
