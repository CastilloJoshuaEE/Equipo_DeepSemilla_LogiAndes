/** Caso de uso de la conversación con los agentes. */
import { inject, Injectable, signal } from '@angular/core';
import { errorMessage } from '../domain/models/api-error.model';
import { ChatMessage, MapDocuments, NoteResult } from '../domain/models/logiandes.model';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { MapsService } from './maps.service';

@Injectable({ providedIn: 'root' })
export class ChatService {
  private readonly gateway = inject(LogiAndesGateway);
  private readonly maps = inject(MapsService);
  private readonly threadId = crypto.randomUUID();

  readonly messages = signal<ChatMessage[]>([]);
  /** Texto del estado de trabajo; vacío cuando no hay una consulta en curso. */
  readonly status = signal('');
  readonly notice = signal('');

  async send(text: string, file?: File): Promise<void> {
    if (this.status() || (!text.trim() && !file)) return;
    this.notice.set('');
    const user: ChatMessage = { role: 'user', content: text || '(imagen adjunta)' };
    let image: NoteResult | null = null;
    try {
      if (file) {
        this.status.set('Leyendo la nota con Gemini Vision…');
        try {
          image = await this.gateway.readNote(file);
          user.json = image;
        } catch (error) {
          this.notice.set(`No se pudo procesar la imagen: ${errorMessage(error)}`);
          if (!text.trim()) return;
        }
      }
      const hasHistory = this.messages().some((m) => m.role === 'assistant');
      this.messages.update((list) => [...list, user]);
      this.status.set('Los agentes están trabajando. Una planificación completa puede tardar entre 20 y 60 s…');
      const result = await this.gateway.sendChat({
        message: text, thread_id: this.threadId, image_result: image, has_history: hasHistory,
      });
      const maps: MapDocuments[] = [];
      for (const names of result.mapas) {
        const fetched = await this.maps.fetch(names);
        maps.push(fetched.documents);
        if (fetched.warnings.length) this.notice.set(fetched.warnings.join('\n'));
      }
      this.messages.update((list) => [...list, { role: 'assistant', content: result.respuesta, maps }]);
      if (result.memoria_reiniciada) {
        this.notice.set('El servidor se reinició y perdió la memoria de esta conversación. '
          + 'Repite los datos anteriores si la respuesta los necesitaba.');
      }
    } catch (error) {
      this.notice.set(`No se pudo procesar la consulta: ${errorMessage(error)} Vuelve a enviarla.`);
    } finally {
      this.status.set('');
    }
  }
}
