import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { NoteService } from './note.service';

describe('NoteService', () => {
  function create(gateway: object = {}): NoteService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(NoteService);
  }

  it('guarda el resultado del análisis', async () => {
    const service = create({ readNote: async () => ({ valida: true }) });
    await service.analyze();
    expect(service.result()?.valida).toBe(true);
  });
});
