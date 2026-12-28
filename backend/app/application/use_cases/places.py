"""Resolución de mercados: nombre -> prefijo ambiguo -> búsqueda semántica."""
import json
import re

from app.domain.locations.matching import AMBIGUITY_GAP, MAX_DISTANCE, _norm, _place_json


class PlaceSearch:
    def __init__(self, store, load_places):
        self.store, self.load_places = store, load_places

    def search(self, consulta: str) -> str:
        q = _norm(consulta)
        places = self.load_places()

        # 1) Coincidencia por nombre completo.
        matches = [p for p in places
                   if re.search(rf"\b{re.escape(_norm(p['Nombre']))}\b", q)]
        if matches:
            best = max(matches, key=lambda p: len(_norm(p["Nombre"])))
            return json.dumps([_place_json(best)], ensure_ascii=False)

        # 2) Prefijo incompleto: la consulta termina en "san" o "santa".
        tokens = q.split()
        if tokens and tokens[-1] in {"san", "santa"}:
            prefix = tokens[-1] + " "
            candidates = [p for p in places if _norm(p["Nombre"]).startswith(prefix)]
            if candidates:
                return ("RESULTADOS AMBIGUOS. Pregunta al usuario cual desea: "
                        + json.dumps([_place_json(p) for p in candidates], ensure_ascii=False))

        # 3) Busqueda semantica con umbral.
        results = [(d, s) for d, s in self.store.search_places(consulta, top_k=5)
                   if float(s) <= MAX_DISTANCE]
        if not results:
            return "No se encontraron mercados."
        output = [{"nombre": d.metadata.get("name"),
                   "id": d.metadata.get("place_id"),
                   "lat": d.metadata.get("lat"),
                   "lon": d.metadata.get("lon"),
                   "zona": d.metadata.get("zona"),
                   "distancia_vectorial": round(float(s), 4),
                   "ficha": d.page_content} for d, s in results]
        if (len(output) > 1 and
                abs(output[0]["distancia_vectorial"]
                    - output[1]["distancia_vectorial"]) < AMBIGUITY_GAP):
            return ("RESULTADOS AMBIGUOS. Pregunta al usuario cual desea. Opciones: "
                    + json.dumps(output[:3], ensure_ascii=False))
        return json.dumps(output[:3], ensure_ascii=False)
