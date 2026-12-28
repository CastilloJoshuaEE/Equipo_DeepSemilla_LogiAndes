/** Flota, mercados y persistencia publicados por el backend. */
import { inject, Injectable, signal } from '@angular/core';
import { errorMessage } from '../domain/models/api-error.model';
import { AppSettings } from '../domain/models/logiandes.model';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';

@Injectable({ providedIn: 'root' })
export class SettingsService {
  private readonly gateway = inject(LogiAndesGateway);
  readonly settings = signal<AppSettings | null>(null);
  readonly error = signal('');

  async load(): Promise<void> {
    if (this.settings()) return;
    this.error.set('');
    try {
      this.settings.set(await this.gateway.getSettings());
    } catch (error) {
      this.error.set(errorMessage(error));
    }
  }
}
