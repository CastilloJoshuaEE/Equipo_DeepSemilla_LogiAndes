/** Pruebas de control de la demostración. Las reglas se ejecutan en el backend. */
import { inject, Injectable, signal } from '@angular/core';
import { errorMessage } from '../domain/models/api-error.model';
import { JudgeRow, Stop, Vehicle } from '../domain/models/logiandes.model';
import { LogiAndesGateway } from '../domain/ports/logiandes.gateway';

/** Resultado de una prueba, independiente de cómo se dibuje. */
export interface TestReport {
  running?: boolean;
  answer?: string;
  data?: { label: string; value: unknown }[];
  rows?: JudgeRow[];
  verdict?: { ok: boolean; text: string };
  error?: string;
}

const BASE = {
  fecha: '2026-12-15', camion: 'LA-02', conductor: 'Juan', mercados: ['San Roque'],
  cajas: { 'San Roque': 80 }, kilometros: 10, duracion: '01:00', costo: 30,
};

const PLATES: Record<string, string> = { 'LA-01': 'PBA-1234', 'LA-02': 'PBC-5671', 'LA-03': 'PBD-9088' };

function verdict(ok: boolean, passed: string, failed: string) {
  return { ok, text: ok ? `Prueba superada: ${passed}` : `Prueba fallida: ${failed}` };
}

@Injectable({ providedIn: 'root' })
export class ControlTestsService {
  private readonly gateway = inject(LogiAndesGateway);
  readonly reports = signal<Record<string, TestReport>>({});

  noInformation() {
    return this.run('rag', async () => {
      const answer = await this.gateway.queryNormative('¿Cuál es el precio de la leche?');
      return { answer, verdict: verdict(answer.toLowerCase().includes('no tengo'),
        'el sistema reconoce que no tiene la información.',
        "respondió algo distinto a 'No tengo esa información'.") };
    });
  }

  missingDriver() {
    return this.run('driver', async () => {
      const data = { ...BASE, conductor: '', kilometros: 12.5, duracion: '01:30', costo: 35 };
      const { conductor: _omitted, ...sent } = data;
      const result = await this.gateway.registerDispatch(data);
      return {
        data: [{ label: 'Datos enviados', value: sent }, { label: 'Resultado', value: result }],
        verdict: verdict(result.registrado === false && !!result.faltantes?.includes('conductor'),
          'el validador rechazó la solicitud sin conductor.',
          'el validador no rechazó la solicitud sin conductor.'),
      };
    });
  }

  fine(question: string) {
    return this.run('fine', async () => {
      const answer = await this.gateway.queryNormative(question);
      return { answer, verdict: verdict(answer.includes('60'),
        'la respuesta cita la multa de USD 60.', 'la respuesta no menciona la multa de USD 60.') };
    });
  }

  plates(vehicles: Record<string, Vehicle>) {
    return this.run('plates', async () => {
      const compared = Object.fromEntries(Object.entries(PLATES).map(([name, plate]) =>
        [name, { placa_config: vehicles[name]?.placa, placa_politica: plate }]));
      return {
        data: [{ label: 'Placas', value: compared }],
        verdict: verdict(Object.entries(PLATES).every(([n, p]) => vehicles[n]?.placa === p),
          'las tres placas coinciden con la política.', 'alguna placa no coincide.'),
      };
    });
  }

  search(id: string, query: string, name: string) {
    return this.run(id, async () => {
      const result = await this.gateway.searchPlaces(query);
      return {
        data: [{ label: 'Resultado', value: result }],
        verdict: verdict(result.includes(name) && !result.includes('RESULTADOS AMBIGUOS'),
          `'${query}' se resuelve sin ambigüedad.`, `'${query}' no se resuelve.`),
      };
    });
  }

  capacity() {
    return this.run('capacity', async () => {
      const stops: Stop[] = ([['San Roque', 80], ['Central', 120], ['Santa Clara', 60], ['Iñaquito', 90]] as const)
        .map(([mercado, cajas]) => ({ mercado, cajas, urgente: mercado === 'San Roque' }));
      const trips = await this.gateway.assignTrips(stops, 200);
      const totals = trips.map((trip) => trip.reduce((sum, stop) => sum + stop.cajas, 0));
      return {
        data: [{ label: 'Viajes', value: { viajes: trips.length, cajas_por_viaje: totals,
          detalle: trips.map((trip) => trip.map((stop) => stop.mercado)) } }],
        verdict: verdict(trips.length === 2 && Math.max(...totals) <= 200,
          '350 cajas se reparten en 2 viajes sin superar 200 por viaje.',
          'la separación por capacidad no es correcta.'),
      };
    });
  }

  zones() {
    return this.run('zones', async () => {
      const cases: Record<string, string> = { 'San Roque': 'A', 'Iñaquito': 'B', 'Quito Sur': 'C' };
      const result = await this.gateway.classifyZones(Object.keys(cases));
      return {
        data: [{ label: 'Zonas', value: result }],
        verdict: verdict(Object.entries(cases).every(([k, v]) => result[k] === v)
          && Object.keys(result).length === 3,
          'las tres zonas se clasifican correctamente.', 'alguna zona no se clasifica bien.'),
      };
    });
  }

  invalid(id: string, changes: Record<string, unknown>, field: string, label: string) {
    return this.run(id, async () => {
      const data = { ...BASE, ...changes };
      const result = await this.gateway.registerDispatch(data);
      return {
        data: [{ label: 'Datos enviados', value: data }, { label: 'Resultado del validador', value: result }],
        verdict: verdict(result.registrado === false && !!result.invalidos?.some((i) => i.includes(field)),
          `el validador rechazó ${label}.`, `el validador aceptó ${label}.`),
      };
    });
  }

  judge() {
    return this.run('judge', async () => {
      const rows = await this.gateway.runJudge();
      const scores = rows.map((r) => r.promedio).filter((s): s is number => s !== null);
      const average = scores.length
        ? ` Promedio general: ${(scores.reduce((a, b) => a + b, 0) / scores.length).toFixed(2)} / 5` : '';
      return { rows, verdict: { ok: true, text: `Evaluación completada: ${rows.length} conversaciones.${average}` } };
    });
  }

  private async run(id: string, action: () => Promise<TestReport>): Promise<void> {
    if (this.reports()[id]?.running) return;
    this.set(id, { running: true });
    try {
      this.set(id, await action());
    } catch (error) {
      this.set(id, { error: errorMessage(error) });
    }
  }

  private set(id: string, report: TestReport): void {
    this.reports.update((all) => ({ ...all, [id]: report }));
  }
}
