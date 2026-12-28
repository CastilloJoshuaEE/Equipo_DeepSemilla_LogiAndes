import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';
import { SessionService } from '../../../application/session.service';
import { SidebarComponent } from './sidebar.component';

describe('SidebarComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: { getObservability: async () => ({ phoenix_url: null, motivo: '' }) } }],
  }));

  it('actualiza la clave de acceso', async () => {
    const fixture = TestBed.createComponent(SidebarComponent);
    const element: HTMLElement = fixture.nativeElement;
    await fixture.whenStable();
    const input = element.querySelector<HTMLInputElement>('#access-key')!;
    input.value = 'abc';
    input.dispatchEvent(new Event('input'));
    expect(TestBed.inject(SessionService).accessKey()).toBe('abc');
  });
});
