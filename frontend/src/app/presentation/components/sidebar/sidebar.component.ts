import { KeyValuePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, effect, inject, signal, untracked } from '@angular/core';
import { ENVIRONMENT } from '../../../application/environment';
import { KnowledgeService } from '../../../application/knowledge.service';
import { ObservabilityService } from '../../../application/observability.service';
import { SessionService } from '../../../application/session.service';
import { SettingsService } from '../../../application/settings.service';
import { TourService } from '../../../application/tour.service';
import { DEMO_SCENARIO } from './demo-scenario';

@Component({
  selector: 'app-sidebar',
  imports: [KeyValuePipe],
  templateUrl: './sidebar.component.html',
  styleUrl: './sidebar.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SidebarComponent {
  readonly session = inject(SessionService);
  readonly knowledge = inject(KnowledgeService);
  readonly observability = inject(ObservabilityService);
  readonly settings = inject(SettingsService);
  readonly tour = inject(TourService);
  readonly backendUrl = inject(ENVIRONMENT).backendUrl;
  readonly demo = DEMO_SCENARIO;
  readonly copied = signal(false);

  /** Estado de visibilidad de la clave de acceso. */
  readonly showKey = signal(false);

  constructor() {
    // Al cambiar de pestaña se vuelve a buscar Phoenix si sigue inactivo.
    effect(() => {
      this.session.tab();
      untracked(() => void this.observability.refreshIfStale());
    });
  }

  toggleKey(): void {
    this.showKey.update(v => !v);
  }

  async copy(): Promise<void> {
    await navigator.clipboard.writeText(this.demo);
    this.copied.set(true);
  }

  /** Recargar la página borra toda la sesión, incluida la memoria de la conversación. */
  restart(): void {
    location.reload();
  }
}