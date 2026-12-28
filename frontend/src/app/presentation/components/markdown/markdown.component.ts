import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { marked } from 'marked';

/** Convierte Markdown en HTML; [innerHTML] aplica el saneado de Angular. */
@Component({
  selector: 'app-markdown',
  templateUrl: './markdown.component.html',
  styleUrl: './markdown.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class MarkdownComponent {
  readonly text = input.required<string>();
  readonly html = computed(() => marked.parse(this.text(), { async: false, breaks: true }));
}
