/** Estado y pasos de la visita guiada. */
import { inject, Injectable, signal } from '@angular/core';
import { SessionService, Tab } from './session.service';

export interface TourStep {
  title: string;
  text: string;
  /** Valor del atributo data-tour del elemento a resaltar. */
  target?: string;
  tab?: Tab;
  sidebar?: boolean;
  /** Si el elemento no existe, el paso se salta. */
  optional?: boolean;
}

export const TOUR_STEPS: TourStep[] = [
  { title: 'Bienvenido a LogiAndes', text: 'En menos de un minuto te mostramos dónde está cada cosa y en qué orden probar el programa. Puedes salir cuando quieras con Omitir.' },
  { title: '1. Prepara las bases vectoriales', text: 'Antes de usar el asistente, pulsa este botón una sola vez. Genera los embeddings con Gemini y crea las colecciones Chroma (normativa y lugares). Tarda unos segundos.', target: 'build', sidebar: true },
  { title: 'Bases listas', text: 'Cuando veas este mensaje, las colecciones Chroma están listas. Ya puedes usar el asistente, la lectura de nota y la planificación directa sin volver a construirlas.', target: 'ready', sidebar: true, optional: true },
  { title: 'Escenario de demostración', text: 'Aquí tienes un mensaje listo para copiar y pegar en el asistente. Reproduce el caso completo con entrega urgente en San Roque.', target: 'demo', sidebar: true },
  { title: '2. Habla con el asistente', text: 'Escribe aquí tu solicitud en lenguaje natural. También puedes adjuntar la nota de pedido.', target: 'chat', tab: 'chat' },
  { title: '3. Lectura de nota (multimodal)', text: 'Sube una foto de la nota de pedido o usa la imagen de ejemplo y pulsa Analizar nota. Gemini Vision extrae mercado, cajas y urgencia y rechaza notas incompletas.', target: 'upload', tab: 'note' },
  { title: '4. Planificación directa', text: 'Elige los mercados, las cajas, el camión y la hora de salida. Sin pasar por el chat se calcula el CVRP y se dibuja el mapa de la ruta.', target: 'markets', tab: 'planning' },
  { title: 'Calcula la ruta', text: 'Con los datos por defecto basta con pulsar este botón. Verás el resumen en JSON (km, tiempos, costos) y el mapa interactivo.', target: 'plan', tab: 'planning' },
  { title: '5. Pruebas de control', text: 'Casos de prueba para la demo: consulta sin respaldo documental, registro sin conductor, consulta normativa, placas, mercados, capacidad y validaciones.', target: 'rag', tab: 'controls' },
  { title: 'Listo', text: 'Ya conoces el recorrido. Puedes repetir esta visita cuando quieras desde el botón Ver visita guiada del panel lateral.', tab: 'chat' },
];

const DONE_KEY = 'lgTourDone';

@Injectable({ providedIn: 'root' })
export class TourService {
  private readonly session = inject(SessionService);
  readonly steps = TOUR_STEPS;
  /** Índice del paso visible; null si la visita está cerrada. */
  readonly index = signal<number | null>(null);

  /** Abre la visita sola únicamente si nunca se completó en este navegador. */
  startFirstTime(): void {
    let done = false;
    try { done = localStorage.getItem(DONE_KEY) === '1'; } catch { /* almacenamiento bloqueado */ }
    if (!done) this.go(0);
  }

  go(index: number): void {
    const i = Math.max(0, Math.min(this.steps.length - 1, index));
    const step = this.steps[i];
    if (step.sidebar) this.session.sidebarOpen.set(true);
    if (step.tab) this.session.tab.set(step.tab);
    this.index.set(i);
  }

  finish(): void {
    this.index.set(null);
    this.session.tab.set('chat');
    try { localStorage.setItem(DONE_KEY, '1'); } catch { /* almacenamiento bloqueado */ }
  }
}
