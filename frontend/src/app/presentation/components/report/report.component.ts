import { JsonPipe, KeyValuePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { TestReport } from '../../../application/control-tests.service';
import { MarkdownComponent } from '../markdown/markdown.component';

@Component({
  selector: 'app-report',
  imports: [JsonPipe, KeyValuePipe, MarkdownComponent],
  templateUrl: './report.component.html',
  styleUrl: './report.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ReportComponent {
  readonly report = input<TestReport | undefined>();

  /** Mantiene el orden original de las columnas de la tabla. */
  readonly keepOrder = () => 0;
}
