import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';

import { ReportComponent } from './report.component';

describe('ReportComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: {} }],
  }));

  it('muestra el veredicto', async () => {
    const fixture = TestBed.createComponent(ReportComponent);
    const element: HTMLElement = fixture.nativeElement;
    fixture.componentRef.setInput('report', { verdict: { ok: true, text: 'Prueba superada' } });
    await fixture.whenStable();
    expect(element.querySelector('.success')?.textContent).toContain('Prueba superada');
  });
});
