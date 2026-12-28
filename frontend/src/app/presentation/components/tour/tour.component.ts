import { ChangeDetectionStrategy, Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { TourService } from '../../../application/tour.service';

interface Box { top: number; left: number; width: number; height: number; }

const CARD_WIDTH = 340;
const CARD_HEIGHT = 260;
const PAD = 6;

@Component({
  selector: 'app-tour',
  templateUrl: './tour.component.html',
  styleUrl: './tour.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '(window:keydown)': 'onKey($event)' },
})
export class TourComponent implements OnInit {
  readonly tour = inject(TourService);
  readonly spot = signal<Box | null>(null);
  readonly card = signal({ top: 16, left: 16 });

  private lastIndex: number | null = null;
  private misses = 0;

  constructor() {
    // Se recoloca periódicamente porque el contenido puede cambiar de tamaño.
    const timer = setInterval(() => this.place(), 200);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
  }

  ngOnInit(): void {
    this.tour.startFirstTime();
  }

  onKey(event: KeyboardEvent): void {
    const index = this.tour.index();
    if (index === null) return;
    if (event.key === 'Escape') this.tour.finish();
    else if (event.key === 'ArrowRight') this.tour.go(index + 1);
    else if (event.key === 'ArrowLeft') this.tour.go(index - 1);
  }

  private place(): void {
    const index = this.tour.index();
    if (index === null) return;
    const step = this.tour.steps[index];
    const changed = index !== this.lastIndex;
    if (changed) { this.lastIndex = index; this.misses = 0; }

    const element = step.target ? document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`) : null;
    if (!element || !element.getClientRects().length) {
      // Un paso opcional que no aparece en unos 2 s se salta.
      if (step.optional && ++this.misses > 10) this.tour.go(index + 1);
      this.spot.set(null);
      this.card.set({
        top: Math.max(12, (innerHeight - CARD_HEIGHT) / 2),
        left: Math.max(12, (innerWidth - CARD_WIDTH) / 2),
      });
      return;
    }
    if (changed || !this.spot()) element.scrollIntoView({ block: 'center' });
    const r = element.getBoundingClientRect();
    this.spot.set({ top: r.top - PAD, left: r.left - PAD, width: r.width + PAD * 2, height: r.height + PAD * 2 });
    const below = r.bottom + PAD + 12;
    const top = below + CARD_HEIGHT < innerHeight ? below : r.top - CARD_HEIGHT - 12;
    this.card.set({
      top: Math.max(12, top),
      left: Math.max(12, Math.min(r.left, innerWidth - CARD_WIDTH - 12)),
    });
  }
}
