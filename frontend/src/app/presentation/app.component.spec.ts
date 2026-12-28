import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { AppComponent } from './app.component';

describe('AppComponent', () => {
  it('no dibuja la aplicación antes de conectar con el servidor', async () => {
    TestBed.configureTestingModule({ providers: [{ provide: LogiAndesGateway, useValue: {} }] });
    const fixture = TestBed.createComponent(AppComponent);
    await fixture.whenStable();
    expect(fixture.nativeElement.querySelector('app-gate-modal')).not.toBeNull();
    expect(fixture.nativeElement.querySelector('main')).toBeNull();
  });
});
