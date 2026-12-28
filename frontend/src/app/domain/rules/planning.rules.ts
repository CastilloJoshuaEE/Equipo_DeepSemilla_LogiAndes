/** Reglas puras para construir las paradas de una planificación directa. */
import { Market, Stop } from '../models/logiandes.model';

/**
 * Combina mercados, cantidades y urgencias.
 * @param selected mercados en el orden en que se eligieron
 * @param boxesText cantidades separadas por coma, en el mismo orden
 * @param urgentText nombres urgentes separados por coma
 * @throws Error con un mensaje para el usuario si los datos no son válidos
 */
export function buildStops(selected: Market[], boxesText: string, urgentText: string): Stop[] {
  if (!selected.length) throw new Error('Selecciona al menos un mercado.');
  const parts = boxesText.split(',').map((part) => part.trim());
  if (!parts.every((part) => /^[+-]?\d+$/.test(part))) {
    throw new Error('Las cantidades deben ser números enteros separados por coma.');
  }
  const quantities = parts.map(Number);
  if (quantities.length !== selected.length) throw new Error('Debe indicar una cantidad por mercado.');
  if (quantities.some((q) => q <= 0)) throw new Error('Las cantidades deben ser enteros mayores que 0.');
  const urgent = new Set(urgentText.split(',').map((n) => n.trim().toLowerCase()).filter(Boolean));
  return selected.map((market, i) => ({
    mercado: market.Nombre,
    lat: Number(market.LATITUD),
    lon: Number(market.LONGITUD),
    cajas: quantities[i],
    urgente: urgent.has(market.Nombre.toLowerCase()),
  }));
}
