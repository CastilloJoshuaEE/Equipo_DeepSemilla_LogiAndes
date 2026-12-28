// Genera public/env.js a partir de las variables de entorno (antes de "start" y "build").
import { writeFileSync } from 'node:fs';

const backendUrl = (process.env.BACKEND_URL || '').trim().replace(/\/+$/, '');
if (!backendUrl && process.env.VERCEL) {
  console.error('Falta la variable BACKEND_URL en Vercel.');
  process.exit(1);
}
const env = {
  backendUrl: backendUrl || 'http://localhost:8000',
  healthTimeoutS: Number(process.env.HEALTH_TIMEOUT_S) || 10,
  retryS: Number(process.env.HEALTH_RETRY_S) || 60,
};
writeFileSync('public/env.js', `window.__env = ${JSON.stringify(env)};\n`);
