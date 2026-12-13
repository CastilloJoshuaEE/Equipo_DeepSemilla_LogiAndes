"""Experimento de conteo de tokens para la Clase 1.

Mide cuantos tokens ocupan las fichas de mercados, el grafo vial y los
documentos de normativa, usando el contador de tokens de Gemini. Si el
contador falla (por ejemplo, porque el modelo no esta disponible), cae a
una estimacion de 3-4 caracteres por token.

Ejecutar con: python experimentos_tokens.py
"""

from pathlib import Path
import google.generativeai as genai
from src.config import (
    API_KEY, PLACES_FILE, GRAPH_FILE, KNOWLEDGE_DIR, LLM_MODEL
)

# Modelo para count_tokens. gemini-2.0-flash es el mas confiable hoy.
MODELO_CONTEO = "gemini-2.0-flash"

# Fallback de estimacion si la API falla: 3.5 caracteres por token es un
# promedio razonable para texto en espanol con tokens de Gemini.
CHARS_POR_TOKEN_ESTIMADO = 3.5


def contar_tokens(texto: str, modelo: str = MODELO_CONTEO) -> int:
    """Cuenta tokens con el contador de Gemini.

    Si la API falla (modelo no disponible, cuota agotada, sin conexion),
    cae a una estimacion de 3.5 caracteres por token y lo indica en la
    salida.

    Args:
        texto: Texto a contar.
        modelo: Nombre del modelo de Gemini a usar para el conteo.

    Returns:
        El numero de tokens (real o estimado).
    """
    if not API_KEY:
        return int(len(texto) / CHARS_POR_TOKEN_ESTIMADO)
    try:
        genai.configure(api_key=API_KEY)
        modelo_obj = genai.GenerativeModel(modelo)
        return modelo_obj.count_tokens(texto).total_tokens
    except Exception as exc:
        print(f"  (contador de {modelo} fallo: {type(exc).__name__}. "
              f"Se estima con {CHARS_POR_TOKEN_ESTIMADO} chars/token)")
        return int(len(texto) / CHARS_POR_TOKEN_ESTIMADO)


def main():
    print("=" * 80)
    print("EXPERIMENTO DE TOKENS — Clase 1")
    print("=" * 80)
    print(f"Modelo LLM del proyecto: {LLM_MODEL}")
    print(f"Modelo para count_tokens: {MODELO_CONTEO}")
    print(f"API key configurada: {'si' if API_KEY else 'no'}")
    print()

    # 1. Fichas de mercados
    fichas_texto = PLACES_FILE.read_text(encoding="utf-8")
    fichas_bytes = PLACES_FILE.stat().st_size
    fichas_chars = len(fichas_texto)
    print("FICHAS DE MERCADOS")
    print(f"  Archivo: {PLACES_FILE.name}")
    print(f"  Bytes: {fichas_bytes:,}")
    print(f"  Caracteres: {fichas_chars:,}")
    fichas_tokens = contar_tokens(fichas_texto)
    print(f"  Tokens: {fichas_tokens:,}")
    print()

    # 2. Grafo vial
    grafo_bytes = GRAPH_FILE.stat().st_size
    print("GRAFO VIAL")
    print(f"  Archivo: {GRAPH_FILE.name}")
    print(f"  Bytes: {grafo_bytes:,}")
    # El GraphML es XML; no lo enviamos completo porque es enorme.
    # Medimos solo los primeros 100 000 caracteres y extrapolamos.
    with open(GRAPH_FILE, "r", encoding="utf-8", errors="ignore") as f:
        muestra = f.read(100_000)
    muestra_tokens = contar_tokens(muestra)
    # Extrapolacion: tokens por caracter de la muestra * bytes totales
    tokens_estimados = int(muestra_tokens * (grafo_bytes / len(muestra)))
    print(f"  Muestra de {len(muestra):,} caracteres: {muestra_tokens:,} tokens")
    print(f"  Tokens estimados del grafo completo: {tokens_estimados:,}")
    print()

    # 3. Documentos de normativa
    print("DOCUMENTOS DE NORMATIVA (por archivo)")
    total_tokens_normativa = 0
    for archivo in sorted(KNOWLEDGE_DIR.glob("*.txt")):
        texto = archivo.read_text(encoding="utf-8")
        tokens = contar_tokens(texto)
        total_tokens_normativa += tokens
        print(f"  {archivo.name}: {len(texto):,} chars, {tokens:,} tokens")
    print(f"  Total normativa: {total_tokens_normativa:,} tokens")
    print()

    # 4. Comparacion con ventanas de contexto
    print("COMPARACION CON VENTANAS DE CONTEXTO TIPICAS")
    ventanas = {
        "Gemini 1.5 Flash": 1_048_576,
        "Gemini 2.0 Flash": 1_048_576,
        "GPT-4o": 128_000,
        "Claude 3.5 Sonnet": 200_000,
        "Modelos locales pequenos (Gemma 3 1B)": 8_192,
    }
    for nombre, tamano in ventanas.items():
        print(f"  {nombre}: {tamano:,} tokens")
    print()

    # 5. Resumen final con numeros para el README
    print("=" * 80)
    print("RESUMEN PARA EL README")
    print("=" * 80)
    print(f"Fichas de mercados: {fichas_bytes:,} bytes, "
          f"{fichas_chars:,} caracteres, {fichas_tokens:,} tokens")
    print(f"Grafo vial: {grafo_bytes:,} bytes, "
          f"{tokens_estimados:,} tokens estimados")
    print(f"Normativa: {total_tokens_normativa:,} tokens en total")
    print()
    print("CONCLUSION")
    print("- Las fichas y el grafo NO se envian completos al LLM porque")
    print("  superan la ventana de contexto de cualquier modelo, o porque")
    print("  consumirian una cantidad enorme de tokens por consulta.")
    print("- En su lugar, se usa RAG: se vectorizan los documentos, se")
    print("  recuperan solo los chunks relevantes (top_k=2 a 4) y se envia")
    print("  al LLM solo ese contexto pequeno.")


if __name__ == "__main__":
    main()