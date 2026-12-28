import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { SessionService } from './session.service';

describe('SessionService', () => {
  function create(gateway: object = {}): SessionService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(SessionService);
  }

  it('inicia en la pestaña del asistente', async () => {
    const service = create({});
    expect(service.tab()).toBe('chat');
  });
});
