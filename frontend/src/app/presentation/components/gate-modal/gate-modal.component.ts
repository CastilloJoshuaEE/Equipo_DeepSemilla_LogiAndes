import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { ServerGateService } from '../../../application/server-gate.service';

@Component({
  selector: 'app-gate-modal',
  templateUrl: './gate-modal.component.html',
  styleUrl: './gate-modal.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class GateModalComponent {
  readonly gate = inject(ServerGateService);
}
