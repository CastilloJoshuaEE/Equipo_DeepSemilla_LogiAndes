"""Pipeline RAG: recuperar -> filtrar por distancia -> generar con citas."""
from app.domain.normative.sections import MAX_DISTANCE, NO_INFO, SYSTEM_PROMPT


class NormativeQueries:
    def __init__(self, store, model):
        self.store, self.model = store, model

    def answer(self, question: str, top_k: int = 4) -> str:
        results = self.store.search_policy(question, top_k)
        relevant = [(d, s) for d, s in results if s <= MAX_DISTANCE]
        if not relevant:
            return NO_INFO
        snippets = [f"[{d.metadata['source']} - seccion {d.metadata['section']}]\n{d.page_content}"
                    for d, _ in relevant]
        return self.model.generate(SYSTEM_PROMPT + "\n\n".join(snippets), question)
