"""Visita guiada (product tour) para la interfaz Streamlit de LogiAndes.

No requiere librerías externas ni CDN: se inyecta JavaScript puro en la página
principal de Streamlit (a través de un componente HTML de altura 0), que dibuja
un overlay oscuro, resalta el elemento de cada paso y muestra una tarjeta con
«Atrás / Omitir / Siguiente», igual que en los product tours típicos.

Uso en app.py:

    from src.tour import render_tour
    ...
    render_tour(st.session_state.tour_nonce)   # al FINAL del script

- Se abre sola la primera vez que el usuario entra (se recuerda en localStorage).
- Se vuelve a abrir incrementando ``st.session_state.tour_nonce`` (botón del sidebar).
"""
import json
import streamlit.components.v1 as components

# ---------------------------------------------------------------------------
# PERSONALIZACIÓN (colores, opacidad y etiquetas de los botones)
# ---------------------------------------------------------------------------
TOUR_CONFIG = {
    "overlay": "#0A1551",      # color del fondo oscurecido
    "highlight": "#7C3AED",    # borde del elemento resaltado y botón principal
    "opacity": 0.56,           # 0 = sin oscurecer, 1 = totalmente oscuro
    "labels": {
        "next": "Siguiente",
        "back": "Atrás",
        "skip": "Omitir",
        "done": "Entendido",
    },
}

# ---------------------------------------------------------------------------
# PASOS
#   tab:      texto de la pestaña que se abre automáticamente antes del paso
#   selector: selector CSS del elemento a resaltar (opcional)
#   contains: filtra los elementos del selector por el texto que contienen
#   sidebar:  True si el elemento vive en el sidebar (se intenta abrirlo)
#   optional: True si el paso se puede saltar cuando el elemento no aparece
# Un paso sin selector se muestra centrado (bienvenida / cierre).
# ---------------------------------------------------------------------------
TOUR_STEPS = [
    {
        "title": "Bienvenido a LogiAndes",
        "text": "En menos de un minuto te mostramos dónde está cada cosa y en qué "
                "orden probar el programa. Puedes salir cuando quieras con «Omitir».",
    },
    {
        "title": "1. Prepara las bases vectoriales",
        "text": "Antes de usar el asistente, pulsa este botón una sola vez. Genera "
                "los embeddings con Gemini y crea las colecciones Chroma "
                "(normativa y lugares). Tarda unos segundos.",
        "selector": '[data-testid="stSidebar"] button',
        "contains": "Construir",
        "sidebar": True,
    },
    {
        "title": "Bases listas",
        "text": "Cuando veas este mensaje, las colecciones Chroma están listas. "
                "Ya puedes usar el asistente, la lectura de nota y la planificación "
                "directa sin volver a construirlas.",
        # st.status no genera un stAlert, así que buscamos el mensaje por texto
        # en cualquier elemento del sidebar. Si no aparece, el paso se salta.
        "selector": '[data-testid="stSidebar"]',
        "contains": "Bases listas",
        "sidebar": True,
        "optional": True,
    },
    {
        "title": "Escenario de demostración",
        "text": "Aquí tienes un mensaje listo para copiar (icono de copiar a la "
                "derecha) y pegar en el asistente. Reproduce el caso completo: "
                "350 cajas, camión LA-02 y entrega urgente en San Roque.",
        # Buscamos el expander por su texto, no por posición, para que funcione
        # aunque el mensaje "Bases listas" haya desplazado el layout.
        "selector": '[data-testid="stSidebar"] [data-testid="stExpander"]',
        "contains": "Escenario de demostración",
        "sidebar": True,
        "optional": True,
    },
    {
        "title": "2. Habla con el asistente",
        "text": "Escribe aquí tu solicitud en lenguaje natural, por ejemplo: "
                "«Planifica 350 cajas para San Roque, Central, Santa Clara e "
                "Iñaquito». También puedes adjuntar la nota de pedido (clip).",
        "tab": "Asistente",
        "selector": '[data-testid="stChatInput"]',
    },
    {
        "title": "3. Lectura de nota (multimodal)",
        "text": "Sube una foto de la nota de pedido o usa la imagen de ejemplo y "
                "pulsa «Analizar nota». Gemini Vision extrae mercado, cajas y "
                "urgencia y rechaza notas incompletas.",
        "tab": "Lectura de nota",
        "selector": '[data-testid="stFileUploader"]',
    },
    {
        "title": "4. Planificación directa",
        "text": "Elige los mercados, las cajas, el camión y la hora de salida. "
                "Sin pasar por el chat se calcula el CVRP y se dibuja el mapa de "
                "la ruta.",
        "tab": "Planificación directa",
        "selector": '[data-testid="stMultiSelect"]',
    },
    {
        "title": "Calcula la ruta",
        "text": "Con los datos por defecto basta con pulsar este botón. Verás el "
                "resumen en JSON (km, tiempos, costos) y el mapa interactivo.",
        "tab": "Planificación directa",
        "selector": "button",
        "contains": "Calcular CVRP",
    },
    {
        "title": "5. Pruebas de control",
        "text": "Casos de prueba para la demo: consulta sin respaldo documental, registro "
                "sin conductor y consulta normativa. Ejecútalos para ver cómo "
                "responde el sistema cuando faltan datos y más.",
        "tab": "Pruebas de control",
        "selector": "button",
        "contains": "Ejecutar prueba RAG",
    },
    {
        "title": "¡Listo!",
        "text": "Ya conoces el recorrido. Puedes repetir esta visita cuando "
                "quieras desde el botón «Ver visita guiada» del panel lateral.",
        "tab": "Asistente",
    },
]

# ---------------------------------------------------------------------------
# JavaScript que se ejecuta en la página padre de Streamlit
# ---------------------------------------------------------------------------
_TOUR_JS = r"""
(function () {
  if (window.__lgTour) return;
  var CFG = __CONFIG__;
  var STEPS = __STEPS__;
  var L = CFG.labels;
  var ST = { idx: 0, active: false, timer: null, ui: null, started: false, nonce: 0 };

  function rgba(hex, a) {
    var h = hex.replace('#', '');
    if (h.length === 3) h = h[0]+h[0]+h[1]+h[1]+h[2]+h[2];
    var n = parseInt(h, 16);
    return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')';
  }
  function visible(el) {
    return !!(el && el.isConnected && el.getClientRects().length && el.offsetWidth > 0);
  }
  function findVisible(sel, contains) {
    var list = document.querySelectorAll(sel);
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (contains && (el.textContent || '').indexOf(contains) === -1) continue;
      if (visible(el)) return el;
    }
    return null;
  }
  function openTab(label) {
    var tabs = document.querySelectorAll('button[role="tab"]');
    for (var i = 0; i < tabs.length; i++) {
      if ((tabs[i].textContent || '').indexOf(label) !== -1) {
        if (tabs[i].getAttribute('aria-selected') !== 'true') tabs[i].click();
        return;
      }
    }
  }
  function openSidebar() {
    if (findVisible('[data-testid="stSidebar"] button')) return;
    var b = document.querySelector('[data-testid="stExpandSidebarButton"]') ||
            document.querySelector('[data-testid="collapsedControl"] button') ||
            document.querySelector('[data-testid="collapsedControl"]');
    if (b) b.click();
  }

  function css() {
    var s = document.createElement('style');
    s.id = 'lg-tour-style';
    s.textContent =
      '#lg-tour-block{position:fixed;inset:0;z-index:999990;background:transparent;}' +
      '#lg-tour-spot{position:fixed;z-index:999991;pointer-events:none;border-radius:10px;' +
      'box-shadow:0 0 0 9999px ' + rgba(CFG.overlay, CFG.opacity) + ';' +
      'transition:all .25s ease;}' +
      '#lg-tour-spot.has-target{outline:3px solid ' + CFG.highlight + ';outline-offset:0;}' +
      '#lg-tour-card{position:fixed;z-index:999992;width:340px;max-width:calc(100vw - 24px);' +
      'background:#fff;color:#0A1551;border-radius:14px;padding:18px 20px 16px;' +
      'box-shadow:0 12px 40px rgba(10,21,81,.35);font-family:"Source Sans Pro",system-ui,sans-serif;' +
      'transition:top .25s ease,left .25s ease;}' +
      '#lg-tour-card .lg-n{font-size:12px;font-weight:700;letter-spacing:.06em;color:#4a5280;margin-bottom:6px;}' +
      '#lg-tour-card .lg-t{font-size:19px;font-weight:700;margin:0 0 8px;line-height:1.25;}' +
      '#lg-tour-card .lg-x{font-size:14.5px;line-height:1.45;margin:0 0 16px;color:#0A1551;}' +
      '#lg-tour-card .lg-b{display:flex;align-items:center;gap:6px;}' +
      '#lg-tour-card .lg-b .sp{flex:1;}' +
      '#lg-tour-card button{font:inherit;font-size:14px;font-weight:700;border:0;cursor:pointer;' +
      'background:transparent;color:#0A1551;padding:8px 12px;border-radius:999px;}' +
      '#lg-tour-card button:hover{background:rgba(10,21,81,.08);}' +
      '#lg-tour-card button.lg-p{background:' + CFG.highlight + ';color:#fff;padding:9px 20px;}' +
      '#lg-tour-card button.lg-p:hover{filter:brightness(1.1);}';
    document.head.appendChild(s);
  }

  function build() {
    css();
    var block = document.createElement('div'); block.id = 'lg-tour-block';
    var spot = document.createElement('div'); spot.id = 'lg-tour-spot';
    var card = document.createElement('div'); card.id = 'lg-tour-card';
    card.setAttribute('role', 'dialog');
    document.body.appendChild(block);
    document.body.appendChild(spot);
    document.body.appendChild(card);
    ST.ui = { block: block, spot: spot, card: card };
  }

  function currentTarget() {
    var step = STEPS[ST.idx];
    if (!step || !step.selector) return null;
    return findVisible(step.selector, step.contains);
  }

  function place(scroll) {
    var u = ST.ui; if (!u) return;
    var vw = window.innerWidth, vh = window.innerHeight;
    var el = currentTarget();
    var card = u.card, spot = u.spot, pad = 6;
    if (el) {
      if (scroll) el.scrollIntoView({ block: 'center', behavior: 'auto' });
      var r = el.getBoundingClientRect();
      spot.className = 'has-target';
      spot.id = 'lg-tour-spot';
      spot.style.left = (r.left - pad) + 'px';
      spot.style.top = (r.top - pad) + 'px';
      spot.style.width = (r.width + pad * 2) + 'px';
      spot.style.height = (r.height + pad * 2) + 'px';
      var cw = card.offsetWidth, ch = card.offsetHeight, top, left;
      left = Math.min(Math.max(r.left, 12), vw - cw - 12);
      if (vh - r.bottom - pad >= ch + 16) top = r.bottom + pad + 12;
      else if (r.top - pad >= ch + 16) top = r.top - pad - ch - 12;
      else if (r.right + cw + 24 < vw) { left = r.right + pad + 12; top = Math.max(12, Math.min(r.top, vh - ch - 12)); }
      else if (r.left - cw - 24 > 0) { left = r.left - pad - cw - 12; top = Math.max(12, Math.min(r.top, vh - ch - 12)); }
      else { top = vh - ch - 16; left = (vw - cw) / 2; }
      card.style.left = left + 'px';
      card.style.top = Math.max(12, top) + 'px';
    } else {
      spot.className = '';
      spot.style.left = (vw / 2) + 'px';
      spot.style.top = (vh / 2) + 'px';
      spot.style.width = '0px';
      spot.style.height = '0px';
      card.style.left = Math.max(12, (vw - card.offsetWidth) / 2) + 'px';
      card.style.top = Math.max(12, (vh - card.offsetHeight) / 2) + 'px';
    }
  }

  function render() {
    var step = STEPS[ST.idx], c = ST.ui.card, last = ST.idx === STEPS.length - 1;
    c.innerHTML = '';
    function el(tag, cls, txt) {
      var e = document.createElement(tag);
      if (cls) e.className = cls;
      if (txt != null) e.textContent = txt;
      return e;
    }
    
    var closeBtn = el('button', 'lg-close', '\u00D7');
    closeBtn.setAttribute('aria-label', 'Cerrar visita guiada');
    closeBtn.style.cssText = 'position:absolute;top:8px;right:8px;width:28px;height:28px;' +
                             'border-radius:50%;background:transparent;color:#0A1551;' +
                             'font-size:20px;line-height:1;padding:0;cursor:pointer;';
    closeBtn.onclick = finish;
    c.appendChild(closeBtn);

    c.appendChild(el('div', 'lg-n', (ST.idx + 1) + ' / ' + STEPS.length));
    c.appendChild(el('h3', 'lg-t', step.title));
    c.appendChild(el('p', 'lg-x', step.text));
    var row = el('div', 'lg-b');
    if (ST.idx > 0) { var b = el('button', '', L.back); b.onclick = function () { go(ST.idx - 1); }; row.appendChild(b); }
    if (!last) { var s = el('button', '', L.skip); s.onclick = finish; row.appendChild(s); }
    row.appendChild(el('span', 'sp'));
    var n = el('button', 'lg-p', last ? L.done : L.next);
    n.onclick = last ? finish : function () { go(ST.idx + 1); };
    row.appendChild(n);
    c.appendChild(row);
  }

  function go(i) {
    ST.idx = Math.max(0, Math.min(STEPS.length - 1, i));
    var step = STEPS[ST.idx];
    if (step.sidebar) openSidebar();
    if (step.tab) openTab(step.tab);
    render();
    place(false);
    // Esperar a que Streamlit pinte el elemento del paso. Si es opcional y no
    // aparece tras N intentos, saltar al siguiente paso en lugar de bloquear.
    var tries = 0;
    var maxTries = step.optional ? 15 : 30;
    (function wait() {
      tries++;
      if (!step.selector) { place(true); return; }
      if (currentTarget()) { place(true); return; }
      if (tries >= maxTries) {
        if (step.optional) {
          // Paso opcional que no apareció: saltar al siguiente.
          if (ST.idx < STEPS.length - 1) { go(ST.idx + 1); return; }
        }
        // Si no es opcional, mostrar el paso centrado sin resaltado.
        place(true);
        return;
      }
      setTimeout(wait, 150);
    })();
  }

  function onKey(e) {
    if (!ST.active) return;
    if (e.key === 'Escape') finish();
    else if (e.key === 'ArrowRight') go(ST.idx + 1);
    else if (e.key === 'ArrowLeft') go(ST.idx - 1);
  }

  function start() {
    if (ST.active) return;
    ST.active = true;
    build();
    go(0);
    ST.timer = setInterval(function () { place(false); }, 200);
    window.addEventListener('resize', onResize);
    window.addEventListener('keydown', onKey, true);
  }
  function onResize() { place(false); }

  function finish() {
    ST.active = false;
    clearInterval(ST.timer);
    window.removeEventListener('resize', onResize);
    window.removeEventListener('keydown', onKey, true);
    ['lg-tour-block', 'lg-tour-spot', 'lg-tour-card', 'lg-tour-style'].forEach(function (id) {
      var n = document.getElementById(id);
      if (n) { try { n.remove(); } catch (e) {} }
    });
    ST.ui = null;
    try { localStorage.setItem('lgTourDone', '1'); } catch (e) {}
    try { openTab('Asistente'); } catch (e) {}
  }

  window.__lgTour = {
    // nonce > 0 y distinto del último => el usuario pidió repetir la visita.
    // nonce == 0 => primera carga: se abre sola solo si nunca se completó.
    maybeStart: function (nonce) {
      if (nonce > 0 && nonce !== ST.nonce) { ST.nonce = nonce; setTimeout(start, 300); return; }
      if (ST.started) return;
      ST.started = true;
      var done = false;
      try { done = localStorage.getItem('lgTourDone') === '1'; } catch (e) {}
      if (!done) setTimeout(start, 1200);
    }
  };
})();
"""


def render_tour(nonce: int = 0) -> None:
    """Inyecta la visita guiada. Llamar al final del script de Streamlit."""
    js = _TOUR_JS.replace("__CONFIG__", json.dumps(TOUR_CONFIG)) \
                 .replace("__STEPS__", json.dumps(TOUR_STEPS, ensure_ascii=False))
    html = f"""
    <script>
    (function () {{
      var P = window.parent;
      try {{
        if (!P.__lgTour) {{
          var s = P.document.createElement('script');
          s.textContent = {json.dumps(js)};
          P.document.head.appendChild(s);
        }}
        P.__lgTour.maybeStart({int(nonce)});
      }} catch (e) {{ console.warn('Visita guiada no disponible:', e); }}
    }})();
    </script>
    """
    components.html(html, height=0)