import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';

import { PlanningComponent } from './planning.component';

describe('PlanningComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: {} }],
  }));

  it('espera la configuración del backend', async () => {
    const fixture = TestBed.createComponent(PlanningComponent);
    const element: HTMLElement = fixture.nativeElement;
    await fixture.whenStable();
    expect(element.textContent).toContain('Esperando la configuración del backend.');
  });
});
