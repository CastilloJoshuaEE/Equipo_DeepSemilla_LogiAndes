import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { MapsService } from './maps.service';

describe('MapsService', () => {
  function create(gateway: object = {}): MapsService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(MapsService);
  }

  it('descarga solo los mapas presentes', async () => {
    const service = create({ getMap: async () => '<html></html>' });
    const result = await service.fetch({ osm: 'a.html', local: null });
    expect(result.documents).toEqual({ osm: '<html></html>' });
  });
});
