/** Construcción y verificación de las bases vectoriales. */
import { inject, Injectable, signal } from '@angular/core';
import { errorMessage } from '../domain/models/api-error.model';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';

export interface IndexState { kind: 'idle' | 'info' | 'success' | 'error'; text: string; }

@Injectable({ providedIn: 'root' })
export class KnowledgeService {
  private readonly gateway = inject(LogiAndesGateway);
  readonly state = signal<IndexState>({ kind: 'idle', text: '' });

  async build(): Promise<void> {
    this.state.set({ kind: 'info', text: 'Leyendo normativa y fichas de mercados…' });
    try {
      const count = await this.gateway.buildIndex();
      this.state.set({ kind: 'success',
        text: `Bases listas — Normativa: ${count.normativa} chunks | Lugares: ${count.lugares} fichas` });
    } catch (error) {
      this.state.set({ kind: 'error', text: `No se pudieron construir las bases. ${errorMessage(error)}` });
    }
  }
}
