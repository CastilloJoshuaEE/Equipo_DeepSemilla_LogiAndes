import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';
import { ServerGateService } from '../../../application/server-gate.service';
import { GateModalComponent } from './gate-modal.component';

describe('GateModalComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: { checkHealth: async () => true } }],
  }));

  it('comprueba el servidor al aceptar', async () => {
    const fixture = TestBed.createComponent(GateModalComponent);
    const element: HTMLElement = fixture.nativeElement;
    await fixture.whenStable();
    element.querySelector<HTMLButtonElement>('button.primary')!.click();
    await fixture.whenStable();
    expect(TestBed.inject(ServerGateService).open()).toBe(false);
  });
});
