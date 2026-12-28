import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { ObservabilityService } from './observability.service';

describe('ObservabilityService', () => {
  function create(gateway: object = {}): ObservabilityService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(ObservabilityService);
  }

  it('conserva el motivo del fallo', async () => {
    const service = create({ getObservability: async () => { throw new Error('apagado'); } });
    await service.refresh();
    expect(service.state()?.motivo).toBe('apagado');
  });
});
