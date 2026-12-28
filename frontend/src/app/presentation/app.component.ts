import { ChangeDetectionStrategy, Component, effect, inject, untracked } from '@angular/core';
import { ServerGateService } from '../application/server-gate.service';
import { SessionService, Tab } from '../application/session.service';
import { SettingsService } from '../application/settings.service';
import { ChatComponent } from './components/chat/chat.component';
import { ControlsComponent } from './components/controls/controls.component';
import { GateModalComponent } from './components/gate-modal/gate-modal.component';
import { NoteComponent } from './components/note/note.component';
import { PlanningComponent } from './components/planning/planning.component';
import { SidebarComponent } from './components/sidebar/sidebar.component';
import { TourComponent } from './components/tour/tour.component';

@Component({
  selector: 'app-root',
  imports: [ChatComponent, ControlsComponent, GateModalComponent, NoteComponent,
    PlanningComponent, SidebarComponent, TourComponent],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AppComponent {
  readonly gate = inject(ServerGateService);
  readonly session = inject(SessionService);
  readonly settings = inject(SettingsService);

  readonly tabs: { id: Tab; label: string }[] = [
    { id: 'chat', label: 'Asistente' },
    { id: 'note', label: 'Lectura de nota' },
    { id: 'planning', label: 'Planificación directa' },
    { id: 'controls', label: 'Pruebas de control' },
  ];

  constructor() {
    // Nada se consulta hasta que /health responda.
    effect(() => {
      if (!this.gate.open()) untracked(() => void this.settings.load());
    });
  }
}
