/** Mensaje de ejemplo que se copia y pega en el asistente. */
export const DEMO_SCENARIO = [
  'Planifica el despacho del martes 15 de diciembre de 2026 usando OBLIGATORIAMENTE los tres camiones: LA-01 (PBA-1234), LA-02 (PBC-5671) y LA-03 (PBD-9088).',
  'PEDIDOS:',
  '- San Roque: 80 cajas, urgente antes de las 08:00.',
  '- Central: 120 cajas.',
  '- Iñaquito: 90 cajas.',
  'Total: 290 cajas. No inventes pedidos ni cantidades.',
  'VALIDA: ubicación, zona, coordenadas de cada mercado y de la planta, usando la base de conocimiento. No inventes ubicaciones.',
  'PARA CADA CAMIÓN verifica: capacidad, cajas asignadas, % ocupación, placa y último dígito, restricciones del martes 15/12/2026, restricciones de zona, horarios de circulación y descarga, tiempo de desplazamiento, hora de salida y llegada, distancia y costo.',
  'Los tres camiones deben tener cajas asignadas y ruta propia. Prohibido dejar un camión con cero cajas o sin recorrido.',
  'MUESTRA el mapa de Quito con las rutas de cada camión, un color distinto por vehículo, y el orden de las paradas.',
  'ANTES DE REGISTRAR: presenta el resumen con entregas planificadas y pendientes, y pide confirmación. NO registres hasta recibir autorización.',
].join('\n');
