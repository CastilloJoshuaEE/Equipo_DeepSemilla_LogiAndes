/** Descarga los mapas HTML generados por el backend. */
import { inject, Injectable } from '@angular/core';
import { errorMessage } from '../domain/models/api-error.model';
import { MapDocuments, MapNames } from '../domain/models/logiandes.model';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';

@Injectable({ providedIn: 'root' })
export class MapsService {
  private readonly gateway = inject(LogiAndesGateway);

  async fetch(names: MapNames): Promise<{ documents: MapDocuments; warnings: string[] }> {
    const documents: MapDocuments = {};
    const warnings: string[] = [];
    for (const kind of ['osm', 'local'] as const) {
      const name = names[kind];
      if (!name) continue;
      try {
        documents[kind] = await this.gateway.getMap(name);
      } catch (error) {
        warnings.push(`No se pudo cargar el mapa: ${errorMessage(error)}`);
      }
    }
    return { documents, warnings };
  }
}
