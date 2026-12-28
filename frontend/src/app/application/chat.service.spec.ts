import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { ChatService } from './chat.service';

describe('ChatService', () => {
  function create(gateway: object = {}): ChatService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(ChatService);
  }

  it('añade la pregunta y la respuesta', async () => {
    const service = create({ sendChat: async () => ({ respuesta: 'Listo', mapas: [], memoria_reiniciada: false }) });
    await service.send('Hola');
    expect(service.messages().map((m) => m.content)).toEqual(['Hola', 'Listo']);
  });
});
