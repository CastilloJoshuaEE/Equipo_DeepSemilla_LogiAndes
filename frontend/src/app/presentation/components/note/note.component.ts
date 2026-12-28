import { JsonPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, effect, inject, signal, untracked } from '@angular/core';
import { NoteService } from '../../../application/note.service';
import { ServerGateService } from '../../../application/server-gate.service';
import { SessionService } from '../../../application/session.service';

@Component({
  selector: 'app-note',
  imports: [JsonPipe],
  templateUrl: './note.component.html',
  styleUrl: './note.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class NoteComponent {
  readonly note = inject(NoteService);
  readonly file = signal<File | undefined>(undefined);

  constructor() {
    const session = inject(SessionService);
    const gate = inject(ServerGateService);
    // La imagen de ejemplo se pide al abrir la pestaña con el servidor disponible.
    effect(() => {
      if (session.tab() === 'note' && !gate.open()) untracked(() => void this.note.loadSample());
    });
  }
}
