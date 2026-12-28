import { TestBed } from '@angular/core/testing';
import { LogiAndesGateway } from '../../../domain/ports/logiandes.gateway';
import { TourService } from '../../../application/tour.service';
import { TourComponent } from './tour.component';

describe('TourComponent', () => {
  beforeEach(() => TestBed.configureTestingModule({
    providers: [{ provide: LogiAndesGateway, useValue: {} }],
  }));

  it('avanza con la tecla de flecha', async () => {
    const fixture = TestBed.createComponent(TourComponent);
    const element: HTMLElement = fixture.nativeElement;
    const tour = TestBed.inject(TourService);
    await fixture.whenStable();
    tour.go(0);
    fixture.componentInstance.onKey(new KeyboardEvent('keydown', { key: 'ArrowRight' }));
    await fixture.whenStable();
    expect(element.textContent).toContain('1. Prepara las bases vectoriales');
  });
});
