import { JsonPipe, KeyValuePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, linkedSignal, signal } from '@angular/core';
import { PlanningService } from '../../../application/planning.service';
import { SettingsService } from '../../../application/settings.service';
import { MapViewComponent } from '../map-view/map-view.component';

const DEFAULT_MARKETS = ['San Roque', 'Central', 'Santa Clara', 'Iñaquito'];
const pad = (n: number) => String(n).padStart(2, '0');

@Component({
  selector: 'app-planning',
  imports: [JsonPipe, KeyValuePipe, MapViewComponent],
  templateUrl: './planning.component.html',
  styleUrl: './planning.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PlanningComponent {
  readonly planning = inject(PlanningService);
  readonly settings = inject(SettingsService);

  /** Se conserva el orden de selección: las cantidades se emparejan en ese orden. */
  readonly selected = linkedSignal<string[]>(() => {
    const names = this.settings.settings()?.mercados.map((m) => m.Nombre) ?? [];
    return DEFAULT_MARKETS.filter((name) => names.includes(name));
  });
  readonly vehicle = linkedSignal(() => Object.keys(this.settings.settings()?.vehiculos ?? {})[1] ?? '');
  readonly boxes = signal('80,120,60,90');
  readonly urgent = signal('San Roque');

  private readonly now = new Date();
  readonly date = signal(`${this.now.getFullYear()}-${pad(this.now.getMonth() + 1)}-${pad(this.now.getDate())}`);
  readonly hour = signal(`${pad(this.now.getHours())}:${pad(this.now.getMinutes())}`);

  toggle(name: string): void {
    this.selected.update((list) => list.includes(name) ? list.filter((n) => n !== name) : [...list, name]);
  }

  calculate(): void {
    const all = this.settings.settings()?.mercados ?? [];
    const markets = this.selected().flatMap((name) => all.filter((m) => m.Nombre === name));
    void this.planning.plan({
      markets, boxes: this.boxes(), urgent: this.urgent(),
      vehicle: this.vehicle(), date: this.date(), hour: this.hour(),
    });
  }
}
