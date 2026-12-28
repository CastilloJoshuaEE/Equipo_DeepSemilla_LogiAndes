/** Modelos del dominio. Los nombres de campo respetan el contrato del backend. */

export interface Vehicle { capacidad: number; placa: string; }

/** Ficha de mercado tal como la entrega el backend. */
export interface Market { Nombre: string; LATITUD: string | number; LONGITUD: string | number; }

export interface AppSettings {
  vehiculos: Record<string, Vehicle>;
  mercados: Market[];
  persistencia: boolean;
}

export interface Stop { mercado: string; cajas: number; urgente: boolean; lat?: number; lon?: number; }

export interface PlanRequest {
  camiones: { camion: string; paradas: Stop[] }[];
  fecha_hora_salida: string;
}

export interface PlanResult {
  mapa_osm_html?: string | null;
  mapa_local_html?: string | null;
  [key: string]: unknown;
}

/** Nombres de archivo de los mapas generados. */
export interface MapNames { osm?: string | null; local?: string | null; }

/** Contenido HTML de los mapas ya descargados. */
export interface MapDocuments { osm?: string; local?: string; }

export interface NoteResult { valida?: boolean; motivo_rechazo?: string; [key: string]: unknown; }

export interface ChatRequest {
  message: string;
  thread_id: string;
  image_result: NoteResult | null;
  has_history: boolean;
}

export interface ChatResponse { respuesta: string; mapas: MapNames[]; memoria_reiniciada: boolean; }

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  json?: unknown;
  maps?: MapDocuments[];
}

export interface IndexCount { normativa: number; lugares: number; }

export interface Observability { phoenix_url: string | null; motivo: string; }

export interface DispatchResult { registrado?: boolean; faltantes?: string[]; invalidos?: string[]; }

export type JudgeRow = Record<string, unknown> & { promedio: number | null };
