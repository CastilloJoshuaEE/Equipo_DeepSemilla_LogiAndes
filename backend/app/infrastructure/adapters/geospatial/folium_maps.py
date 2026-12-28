"""Adaptador de mapas Folium (implementa `MapRendererPort`)."""


from html import escape
from pathlib import Path

import folium

from app.domain.routes.rules import PLANT

from .offline_assets import make_self_contained


class FoliumMapRenderer:
    def __init__(self, network, output_dir: Path):
        self.network, self.output_dir = network, output_dir

    def prune(self, keep: int = 60) -> None:
        """Los mapas son reconstruibles: solo se conservan los más recientes."""
        files = sorted(self.output_dir.glob("mapa_despacho_*.html"),
                       key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep:]:
            old.unlink(missing_ok=True)

    def make_map(self, trips, route_details, filename=None):
        """Genera dos versiones del mapa con nombres unicos.

        - ``mapa_despacho_<sufijo>.html``: sin teselas, con el grafo local
          como fondo. Se usa para descargar, porque no depende de internet ni
          del servidor de teselas de OpenStreetMap y evita el bloqueo HTTP 403.
        - ``mapa_despacho_osm_<sufijo>.html``: con teselas de OpenStreetMap.
          Se usa para mostrar el mapa en la interfaz cuando hay internet.

        El sufijo se genera con ``uuid4().hex[:8]`` para que cada llamada cree
        archivos nuevos y no sobrescriba los mapas de planificaciones anteriores.

        Args:
            trips: Lista de viajes (cada uno una lista de paradas).
            route_details: Lista de detalles con ``ordered_stops`` y ``node_path``.
            filename: Nombre base opcional. Si es None, se usa
                ``mapa_despacho_<sufijo>.html``. Si se pasa un nombre, se le
                inserta el sufijo antes de la extension.

        Returns:
            Tupla ``(osm_path, local_path)`` con las rutas absolutas de los dos
            archivos HTML, o ``(None, None)`` si no se pudo generar ninguno.
        """
        import uuid

        self.output_dir.mkdir(exist_ok=True, parents=True)

        try:
            G = self.network.load()
        except Exception as exc:
            print(f"[make_map] No se pudo cargar el grafo: {exc}")
            return None, None

        # Sufijo unico para esta planificacion. Asi no se sobrescriben los
        # mapas de planificaciones anteriores.
        sufijo = uuid.uuid4().hex[:8]
        if filename is None:
            base_local = f"mapa_despacho_{sufijo}.html"
            base_osm = f"mapa_despacho_osm_{sufijo}.html"
        else:
            # Insertar el sufijo antes de la extension .html
            stem = filename[:-5] if filename.lower().endswith(".html") else filename
            base_local = f"{stem}_{sufijo}.html"
            base_osm = f"{stem}_osm_{sufijo}.html"

        # Reunir coordenadas de la planta, las paradas y el recorrido calculado.
        all_lat = [float(PLANT["lat"])]
        all_lon = [float(PLANT["lon"])]
        for detail in route_details:
            for node in detail["node_path"]:
                all_lat.append(float(G.nodes[node]["y"]))
                all_lon.append(float(G.nodes[node]["x"]))
            for place in detail["ordered_stops"]:
                all_lat.append(float(place["lat"]))
                all_lon.append(float(place["lon"]))

        # Margen alrededor del recorrido para mostrar calles cercanas.
        lat_span = max(all_lat) - min(all_lat) if all_lat else 0
        lon_span = max(all_lon) - min(all_lon) if all_lon else 0
        pad_lat = max(0.004, lat_span * 0.08)
        pad_lon = max(0.004, lon_span * 0.08)
        min_lat, max_lat = min(all_lat) - pad_lat, max(all_lat) + pad_lat
        min_lon, max_lon = min(all_lon) - pad_lon, max(all_lon) + pad_lon

        center = [(min_lat + max_lat) / 2, (min_lon + max_lon) / 2]
        bounds = (min_lat, min_lon, max_lat, max_lon)

        osm_path = None
        local_path = None

        # -------------------------------------------------------------------
        # Intento 1: mapa con tiles de OpenStreetMap (para mostrar en la app)
        # -------------------------------------------------------------------
        try:
            m = folium.Map(
                location=center,
                zoom_start=13,
                tiles="OpenStreetMap",
                control_scale=True,
                prefer_canvas=True,
            )
            self._add_routes_and_markers(m, G, trips, route_details, bounds, mode="osm")
            osm_path = self.output_dir / base_osm
            m.save(str(osm_path))
            make_self_contained(osm_path)
            print(f"[make_map] Mapa con OpenStreetMap generado: {osm_path}")
        except Exception as exc:
            print(f"[make_map] Fallo el mapa con OpenStreetMap: {exc}")

        # -------------------------------------------------------------------
        # Intento 2: mapa sin tiles, con el grafo local como fondo
        # (este es el que se descarga, no depende de internet ni de OSM)
        # -------------------------------------------------------------------
        try:
            m = folium.Map(
                location=center,
                zoom_start=13,
                tiles=None,
                control_scale=True,
                prefer_canvas=True,
            )
            self._add_routes_and_markers(m, G, trips, route_details, bounds, mode="local")
            local_path = self.output_dir / base_local
            m.save(str(local_path))
            make_self_contained(local_path)
            print(f"[make_map] Mapa con grafo local generado: {local_path}")
        except Exception as exc:
            print(f"[make_map] Fallo el mapa con grafo local: {exc}")

        # Devolver ambas rutas (pueden ser None si la version correspondiente fallo)
        return (
            str(osm_path) if osm_path and osm_path.exists() else None,
            str(local_path) if local_path and local_path.exists() else None,
        )


    @staticmethod
    def _add_routes_and_markers(m, G, trips, route_details, bounds, mode="osm"):
        """Agrega al mapa las rutas, los marcadores y la atribucion.

        Args:
            m: Mapa de Folium.
            G: Grafo de NetworkX.
            trips: Lista de viajes.
            route_details: Lista de detalles con ``ordered_stops`` y ``node_path``.
            bounds: Tupla ``(min_lat, min_lon, max_lat, max_lon)`` con los
                limites del area del recorrido.
            mode: ``"osm"`` si el fondo son teselas de OSM, ``"local"`` si es
                el grafo local. Cambia el estilo de las calles y la atribucion.
        """
        min_lat, min_lon, max_lat, max_lon = bounds
        palette = ["blue", "green", "purple", "orange", "red"]

        # Si es modo local, dibujar las calles del grafo como fondo.
        if mode == "local":
            nodes_in_view = {
                node for node, data in G.nodes(data=True)
                if min_lat <= float(data.get("y", 999)) <= max_lat
                and min_lon <= float(data.get("x", 999)) <= max_lon
            }
            road_features = []
            seen_edges = set()
            for u, v, data in G.edges(data=True):
                if u not in nodes_in_view or v not in nodes_in_view:
                    continue
                edge_key = (min(u, v), max(u, v))
                if edge_key in seen_edges:
                    continue
                seen_edges.add(edge_key)
                geometry = data.get("geometry")
                if geometry is not None:
                    coordinates = [[float(x), float(y)] for x, y in geometry]
                else:
                    coordinates = [
                        [float(G.nodes[u]["x"]), float(G.nodes[u]["y"])],
                        [float(G.nodes[v]["x"]), float(G.nodes[v]["y"])],
                    ]
                if len(coordinates) >= 2:
                    road_features.append({
                        "type": "Feature",
                        "properties": {"tipo": "calle"},
                        "geometry": {"type": "LineString", "coordinates": coordinates},
                    })
            if road_features:
                folium.GeoJson(
                    {"type": "FeatureCollection", "features": road_features},
                    name="Calles del grafo local",
                    style_function=lambda feature: {
                        "color": "#aab4be", "weight": 1.2, "opacity": 0.75
                    },
                    control=True,
                ).add_to(m)

        # Marcador de la planta.
        folium.Marker(
            [PLANT["lat"], PLANT["lon"]],
            tooltip="Planta LogiAndes",
            popup="Inicio y fin de los viajes",
            icon=folium.Icon(color="black", icon="industry", prefix="fa"),
        ).add_to(m)

        # Un color por camion (mismo esquema que el modo multi-camion).
        colores_camion = {
            "LA-01": "blue",
            "LA-02": "green",
            "LA-03": "purple",
            "LA-04": "orange",
            "LA-05": "red",
        }

        # Rutas y marcadores de cada viaje.
        for t_index, (trip, detail) in enumerate(zip(trips, route_details)):
            camion = detail.get("camion", "?")
            # Mismo color por camion que en el modo multi-camion. Si no hay
            # camion en el detalle, se cae a la paleta por viaje.
            if camion in colores_camion:
                color = colores_camion[camion]
            else:
                color = palette[t_index % len(palette)]
            coords = [
                (float(G.nodes[node]["y"]), float(G.nodes[node]["x"]))
                for node in detail["node_path"]
            ]
            folium.PolyLine(
                coords, color=color, weight=5, opacity=0.9,
                tooltip=f"{camion} - Viaje {t_index + 1}",
            ).add_to(m)
            for pos, place in enumerate(detail["ordered_stops"], start=1):
                # Etiqueta "camion-posicion": "01-1", "02-1", ...
                etiqueta = f"{camion.split('-')[-1]}-{pos}"
                folium.Marker(
                    [place["lat"], place["lon"]],
                    tooltip=f"{camion} - PARADA: {escape(str(place['mercado']).upper())}",
                    popup=f"{camion}<br>{escape(str(place['mercado']))}<br>Cajas: {place['cajas']}",
                    icon=folium.DivIcon(html=(
                        f'<div style="background:{color};color:white;border-radius:50%;'
                        f'width:32px;height:32px;text-align:center;font-weight:bold;'
                        f'font-size:11px;line-height:32px">{etiqueta}</div>'
                    )),
                ).add_to(m)

        # Atribucion.
        if mode == "osm":
            attribution_text = (
                'Teselas: '
                '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
                '&copy; OpenStreetMap contributors</a>'
            )
        else:
            attribution_text = (
                'Calles: '
                '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
                '&copy; OpenStreetMap contributors</a> &middot; Grafo local del proyecto'
            )
        attribution = folium.Element(
            f'<div style="position:fixed;bottom:8px;left:8px;z-index:9999;'
            f'background:rgba(255,255,255,.92);padding:4px 7px;border:1px solid #bbb;'
            f'font-size:11px">{attribution_text}</div>'
        )
        m.get_root().html.add_child(attribution)
        folium.LayerControl(collapsed=False).add_to(m)
        m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])


    def make_map_multi(self, trips_all, route_details_all, filename=None):
        """Genera un solo mapa con todas las rutas y un color por camion.

        Similar a ``make_map``, pero recibe ``route_details_all`` con el campo
        ``camion`` en cada detalle para colorear las rutas de forma diferenciada.

        Args:
            trips_all: Lista plana de viajes (todas las rutas de todos los camiones).
            route_details_all: Lista de detalles con ``ordered_stops``,
                ``node_path`` y ``camion``.
            filename: Nombre base opcional. Si es None, se genera un sufijo unico.

        Returns:
            Tupla ``(osm_path, local_path)`` con las rutas de los dos HTML.
        """
        import uuid

        self.output_dir.mkdir(exist_ok=True, parents=True)

        try:
            G = self.network.load()
        except Exception as exc:
            print(f"[make_map_multi] No se pudo cargar el grafo: {exc}")
            return None, None

        sufijo = uuid.uuid4().hex[:8]
        if filename is None:
            base_local = f"mapa_despacho_{sufijo}.html"
            base_osm = f"mapa_despacho_osm_{sufijo}.html"
        else:
            stem = filename[:-5] if filename.lower().endswith(".html") else filename
            base_local = f"{stem}_{sufijo}.html"
            base_osm = f"{stem}_osm_{sufijo}.html"

        all_lat = [float(PLANT["lat"])]
        all_lon = [float(PLANT["lon"])]
        for detail in route_details_all:
            for node in detail["node_path"]:
                all_lat.append(float(G.nodes[node]["y"]))
                all_lon.append(float(G.nodes[node]["x"]))
            for place in detail["ordered_stops"]:
                all_lat.append(float(place["lat"]))
                all_lon.append(float(place["lon"]))

        lat_span = max(all_lat) - min(all_lat) if all_lat else 0
        lon_span = max(all_lon) - min(all_lon) if all_lon else 0
        pad_lat = max(0.004, lat_span * 0.08)
        pad_lon = max(0.004, lon_span * 0.08)
        min_lat, max_lat = min(all_lat) - pad_lat, max(all_lat) + pad_lat
        min_lon, max_lon = min(all_lon) - pad_lon, max(all_lon) + pad_lon
        center = [(min_lat + max_lat) / 2, (min_lon + max_lon) / 2]
        bounds = (min_lat, min_lon, max_lat, max_lon)

        osm_path = None
        local_path = None

        try:
            m = folium.Map(location=center, zoom_start=13, tiles="OpenStreetMap",
                           control_scale=True, prefer_canvas=True)
            self._add_routes_and_markers_multi(m, G, route_details_all, bounds, mode="osm")
            osm_path = self.output_dir / base_osm
            m.save(str(osm_path))
            make_self_contained(osm_path)
            print(f"[make_map_multi] Mapa con OpenStreetMap generado: {osm_path}")
        except Exception as exc:
            print(f"[make_map_multi] Fallo el mapa con OpenStreetMap: {exc}")

        try:
            m = folium.Map(location=center, zoom_start=13, tiles=None,
                           control_scale=True, prefer_canvas=True)
            self._add_routes_and_markers_multi(m, G, route_details_all, bounds, mode="local")
            local_path = self.output_dir / base_local
            m.save(str(local_path))
            make_self_contained(local_path)
            print(f"[make_map_multi] Mapa con grafo local generado: {local_path}")
        except Exception as exc:
            print(f"[make_map_multi] Fallo el mapa con grafo local: {exc}")

        return (
            str(osm_path) if osm_path and osm_path.exists() else None,
            str(local_path) if local_path and local_path.exists() else None,
        )


    @staticmethod
    def _add_routes_and_markers_multi(m, G, route_details_all, bounds, mode="osm"):
        """Agrega al mapa todas las rutas con un color por camion."""
        min_lat, min_lon, max_lat, max_lon = bounds
        # Un color por camion (se asignan en orden de aparicion)
        colores_camion = {
            "LA-01": "blue",
            "LA-02": "green",
            "LA-03": "purple",
            "LA-04": "orange",
            "LA-05": "red",
        }

        # Fondo del grafo local si aplica
        if mode == "local":
            nodes_in_view = {
                node for node, data in G.nodes(data=True)
                if min_lat <= float(data.get("y", 999)) <= max_lat
                and min_lon <= float(data.get("x", 999)) <= max_lon
            }
            road_features = []
            seen_edges = set()
            for u, v, data in G.edges(data=True):
                if u not in nodes_in_view or v not in nodes_in_view:
                    continue
                edge_key = (min(u, v), max(u, v))
                if edge_key in seen_edges:
                    continue
                seen_edges.add(edge_key)
                geometry = data.get("geometry")
                if geometry is not None:
                    coordinates = [[float(x), float(y)] for x, y in geometry]
                else:
                    coordinates = [
                        [float(G.nodes[u]["x"]), float(G.nodes[u]["y"])],
                        [float(G.nodes[v]["x"]), float(G.nodes[v]["y"])],
                    ]
                if len(coordinates) >= 2:
                    road_features.append({
                        "type": "Feature",
                        "properties": {"tipo": "calle"},
                        "geometry": {"type": "LineString", "coordinates": coordinates},
                    })
            if road_features:
                folium.GeoJson(
                    {"type": "FeatureCollection", "features": road_features},
                    name="Calles del grafo local",
                    style_function=lambda feature: {
                        "color": "#aab4be", "weight": 1.2, "opacity": 0.75
                    },
                    control=True,
                ).add_to(m)

        # Marcador de la planta
        folium.Marker(
            [PLANT["lat"], PLANT["lon"]],
            tooltip="Planta LogiAndes",
            popup="Inicio y fin de los viajes",
            icon=folium.Icon(color="black", icon="industry", prefix="fa"),
        ).add_to(m)

        # Una capa por camion, con color propio
        for detail in route_details_all:
            camion = detail.get("camion", "?")
            color = colores_camion.get(camion, "gray")
            coords = [
                (float(G.nodes[node]["y"]), float(G.nodes[node]["x"]))
                for node in detail["node_path"]
            ]
            folium.PolyLine(
                coords, color=color, weight=5, opacity=0.9,
                tooltip=f"{camion}",
            ).add_to(m)
            # Numeracion unica por camion: el marcador muestra el numero de
            # parada dentro del camion y el identificador del camion, por
            # ejemplo "LA-01-1", "LA-01-2", "LA-02-1". 
            for pos, place in enumerate(detail["ordered_stops"], start=1):
                etiqueta = f"{camion.split('-')[-1]}-{pos}"  # ej. "01-1", "02-1"
                folium.Marker(
                    [place["lat"], place["lon"]],
                    tooltip=f"{camion} - Parada: {escape(str(place['mercado']))}",
                    popup=f"{camion}<br>{escape(str(place['mercado']))}<br>Cajas: {place['cajas']}",
                    icon=folium.DivIcon(html=(
                        f'<div style="background:{color};color:white;border-radius:50%;'
                        f'width:32px;height:32px;text-align:center;font-weight:bold;'
                        f'font-size:11px;line-height:32px">{etiqueta}</div>'
                    )),
                ).add_to(m)

        if mode == "osm":
            attribution_text = (
                'Teselas: '
                '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
                '&copy; OpenStreetMap contributors</a>'
            )
        else:
            attribution_text = (
                'Calles: '
                '<a href="https://www.openstreetmap.org/copyright" target="_blank">'
                '&copy; OpenStreetMap contributors</a> &middot; Grafo local del proyecto'
            )
        attribution = folium.Element(
            f'<div style="position:fixed;bottom:8px;left:8px;z-index:9999;'
            f'background:rgba(255,255,255,.92);padding:4px 7px;border:1px solid #bbb;'
            f'font-size:11px">{attribution_text}</div>'
        )
        m.get_root().html.add_child(attribution)
        folium.LayerControl(collapsed=False).add_to(m)
        m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])
