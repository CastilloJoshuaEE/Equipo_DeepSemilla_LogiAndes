import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { ControlTestsService } from '../../../application/control-tests.service';
import { SettingsService } from '../../../application/settings.service';
import { ReportComponent } from '../report/report.component';

@Component({
  selector: 'app-controls',
  imports: [ReportComponent],
  templateUrl: './controls.component.html',
  styleUrl: './controls.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ControlsComponent {
  readonly tests = inject(ControlTestsService);
  readonly settings = inject(SettingsService);
  readonly question = signal('¿Cuánto cuesta la multa por detenerse en doble fila en la Amazonas?');

  /** Casos que el validador de despachos debe rechazar. */
  readonly invalidCases = [
    { id: 'km0', title: 'Caso 1 — kilómetros = 0', button: 'Probar km = 0', changes: { kilometros: 0 }, field: 'kilometros', label: 'kilómetros = 0' },
    { id: 'kmneg', title: 'Caso 2 — kilómetros negativos', button: 'Probar km negativos', changes: { kilometros: -5 }, field: 'kilometros', label: 'kilómetros negativos' },
    { id: 'date', title: 'Caso 3 — fecha inválida', button: 'Probar fecha inválida', changes: { fecha: 'cualquier cosa' }, field: 'fecha', label: 'la fecha inválida' },
  ];
}
