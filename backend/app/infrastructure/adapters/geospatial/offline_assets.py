"""Incrusta en el HTML de Folium las librerías que normalmente pide a un CDN.

Así el mapa se dibuja aunque el navegador, un antivirus o la red bloqueen
cdn.jsdelivr.net (error "L is not defined"). Solo las teselas de OSM son externas.
"""
import base64
import re
from functools import lru_cache
from pathlib import Path

VENDOR = Path(__file__).with_name("vendor")
_MIME = {".png": "image/png", ".woff2": "font/woff2"}
_TAG = re.compile(r'<script src="(https?://[^"]+)"></script>'
                  r'|<link rel="stylesheet" href="(https?://[^"]+)"/>')
_NOT_USED = ("bootstrap",)  # el mapa no usa Bootstrap


@lru_cache(maxsize=None)
def _asset(name: str) -> str:
    text = (VENDOR / name).read_text(encoding="utf-8")

    def embed(match):
        file = VENDOR / match.group(1).rsplit("/", 1)[-1]
        if file.suffix in _MIME and file.is_file():
            data = base64.b64encode(file.read_bytes()).decode()
            return f'url("data:{_MIME[file.suffix]};base64,{data}")'
        return 'url("data:,")'  # fuentes e imágenes que el mapa no usa

    if name.endswith(".css"):
        return re.sub(r"""url\(\s*['"]?(?!data:|#)([^'")?#]+)[^)]*\)""", embed, text)
    return text.replace("</script", "<\\/script")


def _replace(match) -> str:
    url = match.group(1) or match.group(2)
    name = url.rsplit("/", 1)[-1]
    if name.startswith(_NOT_USED):
        return ""
    if name == "jquery-3.7.1.min.js":
        name = "jquery.min.js"
    if not (VENDOR / name).is_file():
        return match.group(0)
    if match.group(1):
        return f"<script>{_asset(name)}</script>"
    return f"<style>{_asset(name)}</style>"


def make_self_contained(path: Path) -> None:
    html = path.read_text(encoding="utf-8")
    path.write_text(_TAG.sub(_replace, html), encoding="utf-8")
