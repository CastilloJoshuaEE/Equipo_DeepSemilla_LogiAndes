import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { PlanningService } from './planning.service';

describe('PlanningService', () => {
  function create(gateway: object = {}): PlanningService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(PlanningService);
  }

  it('valida antes de llamar al backend', async () => {
    const service = create({});
    await service.plan({ markets: [], boxes: '', urgent: '', vehicle: 'LA-02', date: '', hour: '' });
    expect(service.error()).toBe('Selecciona al menos un mercado.');
  });
});
