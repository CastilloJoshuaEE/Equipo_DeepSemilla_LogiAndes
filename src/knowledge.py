"""Base de conocimiento de LogiAndes: normativa (RAG) y lugares (fichas).

Mantiene dos colecciones de Chroma persistentes, con cache en memoria para
no reconstruirlas en cada consulta, y detecta cambios en los documentos
para reindexar solo cuando es necesario.
"""

import hashlib
import re
from pathlib import Path

from langchain_core.documents import Document
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from .config import (API_KEY, EMBEDDING_MODEL, CHROMA_DIR, KNOWLEDGE_DIR,
                     LLM_MODEL, PLACES_FILE)
from .utils import content_to_text

# Cache global de stores: se construye una vez y se reutiliza.
_STORES_CACHE = {"policy": None, "places": None}

# Umbral de distancia coseno para aceptar un chunk como relevante.
# Calibrado con experimentos_rag.py: las consultas validas tienen distancia
# maxima ~0.31; las invalidas tienen distancia minima ~0.28. Como los rangos
# se solapan, se deja un umbral permisivo (0.75) y se delega la decision
# final al LLM del paso de generacion.
MAX_DISTANCE = 0.75


def get_embeddings():
    """Devuelve el cliente de embeddings de Gemini.

    Returns:
        Una instancia de `GoogleGenerativeAIEmbeddings` configurada con
        `EMBEDDING_MODEL` y la API key del proyecto.

    Raises:
        RuntimeError: Si falta `GOOGLE_API_KEY` en el archivo `.env`.
    """
    if not API_KEY:
        raise RuntimeError("Falta GOOGLE_API_KEY. Configurala en el archivo .env.")
    return GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL,
                                        google_api_key=API_KEY)


def split_policy_sections(text: str, source: str) -> list:
    """Corta un documento de normativa en un chunk por seccion numerada.

    Args:
        text: Contenido completo del archivo de normativa.
        source: Nombre del archivo de origen, para la metadata.

    Returns:
        Una lista de `Document` de LangChain, uno por cada seccion
        numerada (1., 2., 3., ...) del documento. La metadata incluye
        `source`, `section` y `title`.
    """
    matches = list(re.finditer(r"(?m)^(\d+)\.\s+(.+)$", text))
    docs = []
    for i, match in enumerate(matches):
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chunk = text[start:end].strip()
        docs.append(Document(
            page_content=chunk,
            metadata={
                "source": source,
                "section": match.group(1),
                "title": match.group(2).strip(),
            },
        ))
    return docs


def parse_place_fiches(path: Path = PLACES_FILE) -> list:
    """Lee las fichas de lugares separadas por '---' y devuelve una lista de dicts.

    Args:
        path: Ruta al archivo de fichas. Por defecto usa `PLACES_FILE`.

    Returns:
        Lista de diccionarios, uno por ficha, con las claves del archivo
        (ID, Nombre, LATITUD, LONGITUD, Tipo, Parroquia, etc.).
    """
    raw = path.read_text(encoding="utf-8")
    places = []
    for block in raw.split("---"):
        fields = {}
        for line in block.strip().splitlines():
            if ": " in line:
                key, value = line.split(": ", 1)
                fields[key.strip()] = value.strip()
        if fields.get("ID") and fields.get("LATITUD") and fields.get("LONGITUD"):
            places.append(fields)
    return places


def _huella_documentos() -> str:
    """Calcula un hash MD5 de los documentos de la base de conocimiento.

    Si el hash cambia entre ejecuciones, el indice de Chroma debe
    reconstruirse para reflejar los cambios en los archivos.

    Returns:
        El hash MD5 en formato hexadecimal.
    """
    h = hashlib.md5()
    for file in sorted(KNOWLEDGE_DIR.glob("*.txt")):
        h.update(file.read_bytes())
    for p in parse_place_fiches():
        h.update(p["ID"].encode())
        h.update(p["Nombre"].encode())
        h.update(p["LATITUD"].encode())
        h.update(p["LONGITUD"].encode())
    return h.hexdigest()


def build_vector_stores(force_rebuild: bool = False):
    """Construye o recupera las dos colecciones de Chroma.

    Args:
        force_rebuild: Si es True, borra el directorio de Chroma y
            reconstruye todo desde cero. Por defecto es False.

    Returns:
        Una tupla `(policy_store, places_store)` con las dos colecciones
        de Chroma listas para consultar.

    Note:
        - Si `force_rebuild` es True, reconstruye todo.
        - Si la huella de los documentos cambio, reindexa automaticamente.
        - Si no, reutiliza el cache en memoria o las colecciones persistidas.
    """
    if not force_rebuild and _STORES_CACHE["policy"] is not None:
        return _STORES_CACHE["policy"], _STORES_CACHE["places"]

    embeddings = get_embeddings()
    CHROMA_DIR.mkdir(exist_ok=True, parents=True)
    policy_dir = str(CHROMA_DIR / "normativa")
    places_dir = str(CHROMA_DIR / "lugares")

    # Construir los documentos de normativa (un chunk por seccion).
    policy_docs = []
    for file in sorted(KNOWLEDGE_DIR.glob("*.txt")):
        policy_docs.extend(split_policy_sections(
            file.read_text(encoding="utf-8"), file.name))

    # Construir los documentos de lugares (un chunk por ficha).
    place_docs = []
    for p in parse_place_fiches():
        text = "\n".join(f"{k}: {v}" for k, v in p.items()
                          if k not in {"LATITUD", "LONGITUD"})
        place_docs.append(Document(
            page_content=text,
            metadata={
                "place_id": p["ID"],
                "name": p.get("Nombre", ""),
                "lat": float(p["LATITUD"]),
                "lon": float(p["LONGITUD"]),
                "tipo": p.get("Tipo", ""),
                "parroquia": p.get("Parroquia", ""),
                "zona": ("A" if p.get("Nombre", "").lower() in
                         {"central", "san roque", "san francisco",
                          "santa clara", "arenas"}
                         else ("B" if p.get("Nombre", "").lower() in
                               {"inaquito", "la floresta", "america",
                                "vicentina"} else "C")),
            },
        ))

    if force_rebuild:
        import shutil
        shutil.rmtree(CHROMA_DIR, ignore_errors=True)
        CHROMA_DIR.mkdir(exist_ok=True, parents=True)

    policy_store = Chroma(
        collection_name="logiandes_normativa",
        embedding_function=embeddings,
        persist_directory=policy_dir,
        collection_metadata={"hnsw:space": "cosine"},
    )
    places_store = Chroma(
        collection_name="logiandes_lugares",
        embedding_function=embeddings,
        persist_directory=places_dir,
        collection_metadata={"hnsw:space": "cosine"},
    )

    # Verificar si los documentos cambiaron desde la ultima indexacion.
    huella_file = CHROMA_DIR / "huella.txt"
    huella_actual = _huella_documentos()
    huella_guardada = (huella_file.read_text().strip()
                       if huella_file.exists() else None)

    if force_rebuild or huella_guardada != huella_actual:
        try:
            policy_store.delete_collection()
        except Exception:
            pass
        try:
            places_store.delete_collection()
        except Exception:
            pass
        policy_store = Chroma(
            collection_name="logiandes_normativa",
            embedding_function=embeddings,
            persist_directory=policy_dir,
            collection_metadata={"hnsw:space": "cosine"},
        )
        places_store = Chroma(
            collection_name="logiandes_lugares",
            embedding_function=embeddings,
            persist_directory=places_dir,
            collection_metadata={"hnsw:space": "cosine"},
        )
        if policy_docs:
            policy_store.add_documents(policy_docs)
        if place_docs:
            places_store.add_documents(place_docs)
        huella_file.write_text(huella_actual)

    _STORES_CACHE["policy"] = policy_store
    _STORES_CACHE["places"] = places_store
    return policy_store, places_store


def retrieve_policy(question: str, top_k: int = 4) -> list:
    """Recupera chunks de normativa reutilizando el store cacheado.

    Args:
        question: Pregunta en lenguaje natural.
        top_k: Numero de chunks a recuperar. Por defecto 4.

    Returns:
        Lista de tuplas `(Document, distance)` ordenadas por cercania.
    """
    store, _ = build_vector_stores()
    return store.similarity_search_with_score(question, k=top_k)


def retrieve_places(question: str, top_k: int = 5) -> list:
    """Recupera fichas de lugares reutilizando el store cacheado.

    Args:
        question: Texto del usuario que menciona un lugar.
        top_k: Numero de fichas a recuperar. Por defecto 5.

    Returns:
        Lista de tuplas `(Document, distance)` ordenadas por cercania.
    """
    _, store = build_vector_stores()
    return store.similarity_search_with_score(question, k=top_k)


def answer_policy(question: str, top_k: int = 4) -> str:
    """Pipeline RAG completo: recupera chunks y genera una respuesta con el LLM.

    Args:
        question: Pregunta en lenguaje natural sobre la normativa.
        top_k: Numero de chunks a recuperar. Por defecto 4.

    Returns:
        Respuesta del LLM basada exclusivamente en los chunks recuperados.
        Si no hay chunks relevantes bajo `MAX_DISTANCE`, devuelve
        'No tengo esa informacion en la base de conocimiento de LogiAndes.'
    """
    results = retrieve_policy(question, top_k)
    if not results:
        return "No tengo esa informacion en la base de conocimiento de LogiAndes."

    relevant = [(d, s) for d, s in results if s <= MAX_DISTANCE]
    if not relevant:
        return "No tengo esa informacion en la base de conocimiento de LogiAndes."

    snippets = []
    for doc, score in relevant:
        snippets.append(
            f"[{doc.metadata['source']} - seccion {doc.metadata['section']}]\n"
            f"{doc.page_content}"
        )

    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.messages import SystemMessage, HumanMessage

    llm = ChatGoogleGenerativeAI(
        model=LLM_MODEL, temperature=0, google_api_key=API_KEY
    )
    prompt = (
        "Responde exclusivamente con el contexto. Si no contiene la respuesta, "
        "di literalmente que no tienes esa informacion. No inventes reglas, "
        "multas, horarios ni costos. Cita el archivo y numero de seccion.\n\n"
        + "\n\n".join(snippets)
    )
    response = llm.invoke([
        SystemMessage(content=prompt),
        HumanMessage(content=question),
    ])
    return content_to_text(response.content)