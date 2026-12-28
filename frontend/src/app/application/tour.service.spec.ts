import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { TourService } from './tour.service';

describe('TourService', () => {
  function create(gateway: object = {}): TourService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(TourService);
  }

  it('cambia de pestaña según el paso', async () => {
    const service = create({});
    service.go(5);
    expect(service.index()).toBe(5);
    service.finish();
    expect(service.index()).toBeNull();
  });
});
