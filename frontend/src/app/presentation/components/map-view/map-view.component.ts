import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';
import { DomSanitizer } from '@angular/platform-browser';
import { MapDocuments } from '../../../domain/models/logiandes.model';

/** Muestra el HTML de un mapa generado por el backend dentro de un iframe. */
@Component({
  selector: 'app-map-view',
  templateUrl: './map-view.component.html',
  styleUrl: './map-view.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class MapViewComponent {
  private readonly sanitizer = inject(DomSanitizer);
  readonly maps = input.required<MapDocuments>();
  readonly height = input(500);

  /** El HTML proviene del backend propio; se marca como confiable para srcdoc. */
  readonly visible = computed(() => {
    const html = this.maps().osm || this.maps().local;
    return html ? this.sanitizer.bypassSecurityTrustHtml(html) : null;
  });

  download(): void {
    const url = URL.createObjectURL(new Blob([this.maps().local ?? ''], { type: 'text/html' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'mapa_despacho_logiandes.html';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
