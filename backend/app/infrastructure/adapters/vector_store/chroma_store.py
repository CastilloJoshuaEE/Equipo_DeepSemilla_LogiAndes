"""Dos colecciones Chroma persistentes (normativa y lugares).

Si el índice de trabajo no existe, se copia la semilla versionada en
`data/chroma_seed`. Solo se generan embeddings cuando cambia la huella de los
documentos (o el modelo), igual que en el proyecto original.
"""
import hashlib
import logging
import shutil
import threading

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.domain.locations.fiches import index_zone
from app.domain.normative.sections import split_policy_sections

log = logging.getLogger("logiandes.chroma")
COLLECTIONS = (("normativa", "logiandes_normativa"), ("lugares", "logiandes_lugares"))


class ChromaStore:
    def __init__(self, cfg, load_places):
        self.cfg, self.load_places = cfg, load_places
        self._stores = None
        self._lock = threading.Lock()

    def fingerprint(self) -> str:
        """MD5 de los documentos (mismo algoritmo que el original)."""
        h = hashlib.md5()
        for file in sorted(self.cfg.knowledge_dir.glob("*.txt")):
            h.update(file.read_bytes())
        for p in self.load_places():
            for key in ("ID", "Nombre", "LATITUD", "LONGITUD"):
                h.update(p[key].encode())
        return h.hexdigest()

    def seed(self) -> None:
        target, source = self.cfg.chroma_dir, self.cfg.index_seed_dir
        if not (target / "huella.txt").exists() and (source / "huella.txt").exists():
            shutil.copytree(source, target, dirs_exist_ok=True)
            log.info("Índice Chroma restaurado desde la semilla versionada.")

    def _documents(self) -> tuple:
        policy = [Document(page_content=text, metadata=meta)
                  for file in sorted(self.cfg.knowledge_dir.glob("*.txt"))
                  for text, meta in split_policy_sections(
                      file.read_text(encoding="utf-8"), file.name)]
        places = []
        for p in self.load_places():
            text = "\n".join(f"{k}: {v}" for k, v in p.items()
                             if k not in {"LATITUD", "LONGITUD"})
            places.append(Document(page_content=text, metadata={
                "place_id": p["ID"], "name": p.get("Nombre", ""),
                "lat": float(p["LATITUD"]), "lon": float(p["LONGITUD"]),
                "tipo": p.get("Tipo", ""), "parroquia": p.get("Parroquia", ""),
                "zona": index_zone(p.get("Nombre", "")),
            }))
        return policy, places

    def _open(self, embeddings, folder: str, name: str):
        return Chroma(collection_name=name, embedding_function=embeddings,
                      persist_directory=str(self.cfg.chroma_dir / folder),
                      collection_metadata={"hnsw:space": "cosine"})

    def stores(self) -> tuple:
        with self._lock:
            if self._stores:
                return self._stores
            embeddings = GoogleGenerativeAIEmbeddings(
                model=self.cfg.embedding_model, google_api_key=self.cfg.require_api_key())
            self.seed()
            self.cfg.chroma_dir.mkdir(parents=True, exist_ok=True)
            stores = [self._open(embeddings, *n) for n in COLLECTIONS]
            fingerprint_file = self.cfg.chroma_dir / "huella.txt"
            model_file = self.cfg.chroma_dir / "modelo.txt"
            current = self.fingerprint()
            saved = fingerprint_file.read_text().strip() if fingerprint_file.exists() else None
            saved_model = model_file.read_text().strip() if model_file.exists() else None
            stale = saved != current or saved_model not in (None, self.cfg.embedding_model)
            if stale or not all(s._collection.count() for s in stores):
                log.warning("Reindexando: se generarán embeddings con Gemini.")
                fingerprint_file.unlink(missing_ok=True)
                for store in stores:
                    store.delete_collection()
                stores = [self._open(embeddings, *n) for n in COLLECTIONS]
                for store, docs in zip(stores, self._documents()):
                    if docs:
                        store.add_documents(docs)
                fingerprint_file.write_text(current)
                model_file.write_text(self.cfg.embedding_model)
            self._stores = tuple(stores)
            return self._stores

    def build(self) -> dict:
        policy, places = self.stores()
        return {"normativa": policy._collection.count(), "lugares": places._collection.count()}

    def search_policy(self, question: str, top_k: int = 4) -> list:
        return self.stores()[0].similarity_search_with_score(question, k=top_k)

    def search_places(self, question: str, top_k: int = 5) -> list:
        return self.stores()[1].similarity_search_with_score(question, k=top_k)
