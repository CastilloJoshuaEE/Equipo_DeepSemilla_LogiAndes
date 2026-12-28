/**
 * Compuerta "servidor disponible". Vive solo en memoria: cada carga de la página
 * empieza con el modal abierto.
 */
import { inject, Injectable, signal } from '@angular/core';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { ENVIRONMENT } from './environment';

@Injectable({ providedIn: 'root' })
export class ServerGateService {
  private readonly gateway = inject(LogiAndesGateway);
  readonly retryS = inject(ENVIRONMENT).retryS;

  readonly open = signal(true);
  readonly checking = signal(false);
  /** Segundos para el reintento automático; null si no hay ninguno programado. */
  readonly secondsLeft = signal<number | null>(null);
  /** Pasa a true tras la primera conexión, para conservar el estado de la pantalla. */
  readonly openedOnce = signal(false);

  private timer?: ReturnType<typeof setInterval>;

  async check(): Promise<void> {
    if (this.checking()) return;
    this.stopTimer();
    this.checking.set(true);
    const ok = await this.gateway.checkHealth();
    this.checking.set(false);
    if (ok) {
      this.open.set(false);
      this.openedOnce.set(true);
      this.secondsLeft.set(null);
    } else {
      this.startCountdown();
    }
  }

  /** Reabre el modal desde cualquier punto (no repite la petición fallida). */
  trip(): void {
    this.stopTimer();
    this.secondsLeft.set(null);
    this.open.set(true);
  }

  private startCountdown(): void {
    this.secondsLeft.set(this.retryS);
    this.timer = setInterval(() => {
      const left = (this.secondsLeft() ?? 1) - 1;
      this.secondsLeft.set(left);
      if (left <= 0) void this.check();
    }, 1000);
  }

  private stopTimer(): void {
    clearInterval(this.timer);
  }
}
