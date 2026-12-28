import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';
import { SessionService } from '../../application/session.service';
import { LogiAndesGateway } from '../../domain/ports/logiandes.gateway';
import { apiInterceptor } from './api.interceptor';

describe('apiInterceptor', () => {
  it('añade la clave y muestra el detalle del backend', async () => {
    TestBed.configureTestingModule({ providers: [
      provideHttpClient(withInterceptors([apiInterceptor])), provideHttpClientTesting(),
      { provide: LogiAndesGateway, useValue: {} },
    ] });
    TestBed.inject(SessionService).accessKey.set('secreta');
    const result = firstValueFrom(TestBed.inject(HttpClient).get('/api/v1/config'));
    const call = TestBed.inject(HttpTestingController).expectOne('/api/v1/config');
    expect(call.request.headers.get('X-Access-Key')).toBe('secreta');
    call.flush({ detail: 'Clave inválida' }, { status: 401, statusText: 'Unauthorized' });
    await expect(result).rejects.toThrow('Clave inválida');
  });
});
