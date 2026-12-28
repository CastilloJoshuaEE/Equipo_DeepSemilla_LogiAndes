/** Planificación directa (CVRP) sin pasar por el chat. */
import { inject, Injectable, signal } from '@angular/core';
import { errorMessage } from '../domain/models/api-error.model';
import { MapDocuments, Market, PlanResult } from '../domain/models/logiandes.model';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';
import { buildStops } from '../domain/rules/planning.rules';
import { MapsService } from './maps.service';

export interface PlanForm {
  markets: Market[];
  boxes: string;
  urgent: string;
  vehicle: string;
  date: string;
  hour: string;
}

@Injectable({ providedIn: 'root' })
export class PlanningService {
  private readonly gateway = inject(LogiAndesGateway);
  private readonly maps = inject(MapsService);

  readonly busy = signal(false);
  readonly error = signal('');
  readonly warnings = signal<string[]>([]);
  readonly result = signal<PlanResult | null>(null);
  readonly documents = signal<MapDocuments>({});

  async plan(form: PlanForm): Promise<void> {
    this.error.set('');
    this.warnings.set([]);
    this.result.set(null);
    this.documents.set({});
    this.busy.set(true);
    try {
      const paradas = buildStops(form.markets, form.boxes, form.urgent);
      if (!form.date || !form.hour) throw new Error('Indica la fecha y la hora de salida.');
      const result = await this.gateway.planRoute({
        camiones: [{ camion: form.vehicle, paradas }],
        fecha_hora_salida: `${form.date} ${form.hour}`,
      });
      this.result.set(result);
      const { documents, warnings } = await this.maps.fetch(
        { osm: result.mapa_osm_html, local: result.mapa_local_html });
      if (!documents.osm && !documents.local) {
        warnings.push('No se pudo generar el mapa. El plan de viajes y los costos siguen siendo válidos.');
      }
      this.documents.set(documents);
      this.warnings.set(warnings);
    } catch (error) {
      this.error.set(errorMessage(error));
    } finally {
      this.busy.set(false);
    }
  }
}
