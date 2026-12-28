import { buildStops } from './planning.rules';

const markets = [{ Nombre: 'San Roque', LATITUD: '-0.2', LONGITUD: '-78.5' }];

describe('buildStops', () => {
  it('construye la parada y marca la urgencia', () => {
    expect(buildStops(markets, ' 80 ', 'san roque')[0]).toEqual(
      { mercado: 'San Roque', lat: -0.2, lon: -78.5, cajas: 80, urgente: true });
  });

  it('rechaza cantidades inválidas', () => {
    expect(() => buildStops(markets, '1.5', '')).toThrow();
    expect(() => buildStops(markets, '0', '')).toThrow();
    expect(() => buildStops(markets, '1,2', '')).toThrow();
    expect(() => buildStops([], '1', '')).toThrow();
  });
});
