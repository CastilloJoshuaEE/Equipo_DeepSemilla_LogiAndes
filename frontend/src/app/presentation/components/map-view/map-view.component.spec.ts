import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';

import { MapViewComponent } from './map-view.component';

describe('MapViewComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: {} }],
  }));

  it('ofrece la descarga solo si hay mapa local', async () => {
    const fixture = TestBed.createComponent(MapViewComponent);
    const element: HTMLElement = fixture.nativeElement;
    fixture.componentRef.setInput('maps', { osm: '<p>mapa</p>' });
    await fixture.whenStable();
    expect(element.querySelector('iframe')).not.toBeNull();
    expect(element.querySelector('button')).toBeNull();
  });
});
