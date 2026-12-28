import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { ControlTestsService } from './control-tests.service';

describe('ControlTestsService', () => {
  function create(gateway: object = {}): ControlTestsService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(ControlTestsService);
  }

  it('aprueba la clasificación de zonas', async () => {
    const service = create({ classifyZones: async () => ({ 'San Roque': 'A', 'Iñaquito': 'B', 'Quito Sur': 'C' }) });
    await service.zones();
    expect(service.reports()['zones'].verdict?.ok).toBe(true);
  });
});
