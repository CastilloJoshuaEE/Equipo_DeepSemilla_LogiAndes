import { JsonPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { ChatService } from '../../../application/chat.service';
import { MapViewComponent } from '../map-view/map-view.component';
import { MarkdownComponent } from '../markdown/markdown.component';

@Component({
  selector: 'app-chat',
  imports: [JsonPipe, MapViewComponent, MarkdownComponent],
  templateUrl: './chat.component.html',
  styleUrl: './chat.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatComponent {
  readonly chat = inject(ChatService);
  readonly text = signal('');
  readonly file = signal<File | undefined>(undefined);

  pick(input: HTMLInputElement): void {
    this.file.set(input.files?.[0]);
  }

  /** Envía el mensaje y limpia la caja de texto y el adjunto. */
  submit(fileInput: HTMLInputElement): void {
    if (this.chat.status() || (!this.text().trim() && !this.file())) return;
    void this.chat.send(this.text(), this.file());
    this.text.set('');
    this.file.set(undefined);
    fileInput.value = '';
  }

  /** Enter envía; Shift+Enter inserta una línea. */
  onEnter(event: Event, fileInput: HTMLInputElement): void {
    if ((event as KeyboardEvent).shiftKey) return;
    event.preventDefault();
    this.submit(fileInput);
  }
}
