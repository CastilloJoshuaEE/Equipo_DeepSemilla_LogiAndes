/**
 * Puerto de salida hacia el backend. Las capas de aplicación dependen de esta
 * abstracción y nunca de HttpClient.
 */
import {
  AppSettings, ChatRequest, ChatResponse, DispatchResult, IndexCount, JudgeRow,
  NoteResult, Observability, PlanRequest, PlanResult, Stop,
} from '../models/logiandes.model';

export abstract class LogiAndesGateway {
  abstract checkHealth(): Promise<boolean>;
  abstract getSettings(): Promise<AppSettings>;
  abstract getObservability(): Promise<Observability>;
  abstract getSampleImage(): Promise<Blob>;
  abstract getMap(name: string): Promise<string>;
  /** Sin archivo, el backend analiza la nota de ejemplo. */
  abstract readNote(file?: File): Promise<NoteResult>;
  abstract sendChat(request: ChatRequest): Promise<ChatResponse>;
  abstract buildIndex(): Promise<IndexCount>;
  abstract queryNormative(question: string): Promise<string>;
  abstract searchPlaces(query: string): Promise<string>;
  abstract planRoute(request: PlanRequest): Promise<PlanResult>;
  abstract assignTrips(stops: Stop[], capacity: number): Promise<Stop[][]>;
  abstract classifyZones(markets: string[]): Promise<Record<string, string>>;
  abstract registerDispatch(data: Record<string, unknown>): Promise<DispatchResult>;
  abstract runJudge(): Promise<JudgeRow[]>;
}
