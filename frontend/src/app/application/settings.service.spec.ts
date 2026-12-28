import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { SettingsService } from './settings.service';

describe('SettingsService', () => {
  function create(gateway: object = {}): SettingsService {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: gateway }] });
    return TestBed.inject(SettingsService);
  }

  it('guarda el mensaje de error', async () => {
    const service = create({ getSettings: async () => { throw new Error('sin clave'); } });
    await service.load();
    expect(service.error()).toBe('sin clave');
  });
});
