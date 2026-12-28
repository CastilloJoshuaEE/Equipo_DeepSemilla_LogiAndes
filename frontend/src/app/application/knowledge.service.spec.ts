import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { KnowledgeService } from './knowledge.service';

describe('KnowledgeService', () => {
  function create(gateway: object = {}): KnowledgeService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(KnowledgeService);
  }

  it('informa que las bases están listas', async () => {
    const service = create({ buildIndex: async () => ({ normativa: 3, lugares: 4 }) });
    await service.build();
    expect(service.state().kind).toBe('success');
  });
});
