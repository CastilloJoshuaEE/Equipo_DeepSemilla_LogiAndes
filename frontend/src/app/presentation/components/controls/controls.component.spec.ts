import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';

import { ControlsComponent } from './controls.component';

describe('ControlsComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: {} }],
  }));

  it('deshabilita las placas sin configuración', async () => {
    const fixture = TestBed.createComponent(ControlsComponent);
    const element: HTMLElement = fixture.nativeElement;
    await fixture.whenStable();
    const button = Array.from(element.querySelectorAll('button')).find((b) => b.textContent?.includes('Verificar placas'));
    expect(button?.disabled).toBe(true);
  });
});
