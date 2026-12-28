/** Lectura multimodal de notas de pedido. */
import { inject, Injectable, signal } from '@angular/core';
import { errorMessage } from '../domain/models/api-error.model';
import { NoteResult } from '../domain/models/logiandes.model';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';

@Injectable({ providedIn: 'root' })
export class NoteService {
  private readonly gateway = inject(LogiAndesGateway);
  readonly sampleUrl = signal('');
  readonly result = signal<NoteResult | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');

  async loadSample(): Promise<void> {
    if (this.sampleUrl()) return;
    try {
      this.sampleUrl.set(URL.createObjectURL(await this.gateway.getSampleImage()));
    } catch (error) {
      this.error.set(errorMessage(error));
    }
  }

  async analyze(file?: File): Promise<void> {
    this.busy.set(true);
    this.error.set('');
    this.result.set(null);
    try {
      this.result.set(await this.gateway.readNote(file));
    } catch (error) {
      this.error.set(errorMessage(error));
    } finally {
      this.busy.set(false);
    }
  }
}
