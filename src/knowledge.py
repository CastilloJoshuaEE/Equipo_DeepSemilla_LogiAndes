import re
from pathlib import Path
from langchain_core.documents import Document
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from .config import API_KEY, EMBEDDING_MODEL, CHROMA_DIR, KNOWLEDGE_DIR, PLACES_FILE
from .utils import content_to_text

def get_embeddings():
    if not API_KEY:
        raise RuntimeError("Falta GOOGLE_API_KEY. Configúrala en el archivo .env.")
    return GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, google_api_key=API_KEY)

def split_policy_sections(text: str, source: str):
    # Conserva cada sección numerada como un chunk independiente.
    matches = list(re.finditer(r"(?m)^(\d+)\.\s+(.+)$", text))
    docs = []
    for i, match in enumerate(matches):
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chunk = text[start:end].strip()
        docs.append(Document(page_content=chunk,
            metadata={"source": source, "section": match.group(1),
                      "title": match.group(2).strip()}))
    return docs

def parse_place_fiches(path: Path = PLACES_FILE):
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

def build_vector_stores(force_rebuild=False):
    """Crea dos colecciones independientes: normativa y lugares."""
    embeddings = get_embeddings()
    CHROMA_DIR.mkdir(exist_ok=True, parents=True)
    policy_dir = str(CHROMA_DIR / "normativa")
    places_dir = str(CHROMA_DIR / "lugares")

    policy_docs = []
    for file in sorted(KNOWLEDGE_DIR.glob("*.txt")):
        policy_docs.extend(split_policy_sections(
            file.read_text(encoding="utf-8"), file.name))

    place_docs = []
    for p in parse_place_fiches():
        # Las coordenadas se guardan exclusivamente en metadata.
        text = "\n".join(f"{k}: {v}" for k, v in p.items()
                          if k not in {"LATITUD", "LONGITUD"})
        place_docs.append(Document(page_content=text, metadata={
            "place_id": p["ID"], "name": p.get("Nombre", ""),
            "lat": float(p["LATITUD"]), "lon": float(p["LONGITUD"]),
            "tipo": p.get("Tipo", ""), "parroquia": p.get("Parroquia", ""),
            "zona": "A" if p.get("Nombre", "").lower() in
                    {"central", "san roque", "san francisco", "santa clara", "arenas"}
                    else ("B" if p.get("Nombre", "").lower() in
                    {"iñaquito", "la floresta", "américa", "vicentina"} else "C")
        }))

    if force_rebuild:
        import shutil
        shutil.rmtree(CHROMA_DIR, ignore_errors=True)
        CHROMA_DIR.mkdir(exist_ok=True, parents=True)

    policy_store = Chroma(
        collection_name="logiandes_normativa",
        embedding_function=embeddings,
        persist_directory=policy_dir,
        collection_metadata={"hnsw:space": "cosine"})
    places_store = Chroma(
        collection_name="logiandes_lugares",
        embedding_function=embeddings,
        persist_directory=places_dir,
        collection_metadata={"hnsw:space": "cosine"})

    # Evita duplicar datos en reinicios: reconstrucción controlada por colección.
    if force_rebuild or policy_store._collection.count() == 0:
        if policy_docs:
            policy_store.add_documents(policy_docs)
    if force_rebuild or places_store._collection.count() == 0:
        if place_docs:
            places_store.add_documents(place_docs)
    return policy_store, places_store

def retrieve_policy(question: str, top_k=4):
    store, _ = build_vector_stores()
    return store.similarity_search_with_score(question, k=top_k)

def retrieve_places(question: str, top_k=5):
    _, store = build_vector_stores()
    return store.similarity_search_with_score(question, k=top_k)

def answer_policy(question: str, top_k=4):
    results = retrieve_policy(question, top_k)
    if not results:
        return "No tengo esa información en la base de conocimiento de LogiAndes."
    # Umbral coseno conservador: scores Chroma representan distancia.
    relevant = [(d, s) for d, s in results if s <= 0.75]
    if not relevant:
        return "No tengo esa información en la base de conocimiento de LogiAndes."
    snippets = []
    for doc, score in relevant:
        snippets.append(f"[{doc.metadata['source']} – sección {doc.metadata['section']}]\n{doc.page_content}")
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.messages import SystemMessage, HumanMessage
    llm = ChatGoogleGenerativeAI(model="gemini-3.1-flash-lite",
          temperature=0, google_api_key=API_KEY)
    prompt = ("Responde exclusivamente con el contexto. Si no contiene la respuesta, "
              "di literalmente que no tienes esa información. No inventes reglas, "
              "multas, horarios ni costos. Cita el archivo y número de sección.\n\n"
              + "\n\n".join(snippets))
    response = llm.invoke([SystemMessage(content=prompt),
                           HumanMessage(content=question)])
    return content_to_text(response.content)
