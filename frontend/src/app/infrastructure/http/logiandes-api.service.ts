/** Adaptador HTTP del puerto LogiAndesGateway. */
import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import {
  AppSettings, ChatRequest, ChatResponse, DispatchResult, IndexCount, JudgeRow,
  NoteResult, Observability, PlanRequest, PlanResult, Stop,
} from '../../domain/models/logiandes.model';
import { LogiAndesGateway } from '../../domain/ports/logiandes.gateway';
import { ENVIRONMENT } from '../../application/environment';

/** Tiempos de espera en milisegundos. */
const DEFAULT_MS = 120_000;
const LONG_MS = 300_000;
const JUDGE_MS = 600_000;

@Injectable({ providedIn: 'root' })
export class LogiAndesApiService extends LogiAndesGateway {
  private readonly http = inject(HttpClient);
  private readonly env = inject(ENVIRONMENT);

  async checkHealth(): Promise<boolean> {
    try {
      const body = await firstValueFrom(this.http.get<{ status?: string }>(
        `${this.env.backendUrl}/health`, { timeout: this.env.healthTimeoutS * 1000 }));
      return body?.status === 'ok';
    } catch {
      return false;
    }
  }

  getSettings() { return this.get<AppSettings>('/config'); }
  getObservability() { return this.get<Observability>('/observability', 20_000); }

  getSampleImage(): Promise<Blob> {
    return firstValueFrom(this.http.get(this.url('/sample-image'), { responseType: 'blob', timeout: DEFAULT_MS }));
  }

  getMap(name: string): Promise<string> {
    return firstValueFrom(this.http.get(this.url(`/maps/${encodeURIComponent(name)}`),
      { responseType: 'text', timeout: DEFAULT_MS }));
  }

  readNote(file?: File): Promise<NoteResult> {
    let body: FormData | null = null;
    if (file) {
      body = new FormData();
      body.append('file', file, file.name);
    }
    return this.post<NoteResult>('/vision/notes', body);
  }

  sendChat(request: ChatRequest) { return this.post<ChatResponse>('/chat', request, LONG_MS); }
  buildIndex() { return this.post<IndexCount>('/knowledge/index', null, LONG_MS); }
  planRoute(request: PlanRequest) { return this.post<PlanResult>('/routes/plan', request, LONG_MS); }
  registerDispatch(data: Record<string, unknown>) { return this.post<DispatchResult>('/dispatches', data); }
  classifyZones(mercados: string[]) { return this.post<Record<string, string>>('/routes/zones', { mercados }); }

  async queryNormative(question: string) {
    return (await this.post<{ respuesta: string }>('/normative/query', { question })).respuesta;
  }

  async searchPlaces(query: string) {
    return (await this.post<{ resultado: string }>('/places/search', { query })).resultado;
  }

  async assignTrips(paradas: Stop[], capacidad: number) {
    return (await this.post<{ viajes: Stop[][] }>('/routes/assign-trips', { paradas, capacidad })).viajes;
  }

  async runJudge() {
    return (await this.post<{ resultados: JudgeRow[] }>('/evaluation/judge', null, JUDGE_MS)).resultados;
  }

  private url(path: string): string { return `${this.env.backendUrl}/api/v1${path}`; }

  private get<T>(path: string, timeout = DEFAULT_MS): Promise<T> {
    return firstValueFrom(this.http.get<T>(this.url(path), { timeout }));
  }

  private post<T>(path: string, body: unknown, timeout = DEFAULT_MS): Promise<T> {
    return firstValueFrom(this.http.post<T>(this.url(path), body, { timeout }));
  }
}
