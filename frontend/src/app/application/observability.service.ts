/** Detección de Phoenix, que puede arrancarse después que la aplicación. */
import { inject, Injectable, signal } from '@angular/core';
import { errorMessage } from '../domain/models/api-error.model';
import { Observability } from '../domain/models/logiandes.model';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';

@Injectable({ providedIn: 'root' })
export class ObservabilityService {
  private readonly gateway = inject(LogiAndesGateway);
  private checkedAt = 0;
  readonly state = signal<Observability | null>(null);

  /** Vuelve a consultar si Phoenix no estaba activo hace más de 15 s. */
  async refreshIfStale(): Promise<void> {
    if (!this.state() || (!this.state()!.phoenix_url && Date.now() - this.checkedAt > 15_000)) {
      await this.refresh();
    }
  }

  async refresh(): Promise<void> {
    this.checkedAt = Date.now();
    try {
      this.state.set(await this.gateway.getObservability());
    } catch (error) {
      this.state.set({ phoenix_url: null, motivo: errorMessage(error) });
    }
  }
}
