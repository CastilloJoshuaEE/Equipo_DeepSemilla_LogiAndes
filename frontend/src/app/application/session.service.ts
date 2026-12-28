/** Estado de la sesión en memoria: clave de acceso, pestaña activa y panel lateral. */
import { Injectable, signal } from '@angular/core';

export type Tab = 'chat' | 'note' | 'planning' | 'controls';

@Injectable({ providedIn: 'root' })
export class SessionService {
  readonly accessKey = signal('');
  readonly tab = signal<Tab>('chat');
  readonly sidebarOpen = signal(true);
}
