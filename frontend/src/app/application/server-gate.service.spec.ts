import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { ServerGateService } from './server-gate.service';

describe('ServerGateService', () => {
  function create(gateway: object = {}): ServerGateService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(ServerGateService);
  }

  it('abre la compuerta cuando el servidor responde', async () => {
    const service = create({ checkHealth: async () => true });
    await service.check();
    expect(service.open()).toBe(false);
    service.trip();
    expect(service.open()).toBe(true);
  });
});
