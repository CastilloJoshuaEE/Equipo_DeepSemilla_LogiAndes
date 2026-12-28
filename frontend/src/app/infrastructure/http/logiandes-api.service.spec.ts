import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { LogiAndesApiService } from './logiandes-api.service';

describe('LogiAndesApiService', () => {
  let service: LogiAndesApiService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    service = TestBed.inject(LogiAndesApiService);
    http = TestBed.inject(HttpTestingController);
  });
  afterEach(() => http.verify());

  it('consulta /health y exige status ok', async () => {
    const result = service.checkHealth();
    http.expectOne('http://localhost:8000/health').flush({ status: 'ok' });
    expect(await result).toBe(true);
  });

  it('envía la pregunta normativa y devuelve la respuesta', async () => {
    const result = service.queryNormative('multa');
    const call = http.expectOne('http://localhost:8000/api/v1/normative/query');
    expect(call.request.body).toEqual({ question: 'multa' });
    call.flush({ respuesta: 'USD 60' });
    expect(await result).toBe('USD 60');
  });
});
