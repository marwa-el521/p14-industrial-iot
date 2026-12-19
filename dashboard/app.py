"""
Dashboard de supervision industrielle — Projet P14 Industrial IoT.

Le dashboard communique uniquement avec FastAPI (http://127.0.0.1:8000).
Les seuils d'alerte sont importés de common/thresholds.py pour rester
identiques à ceux du moteur d'alertes.
"""

import base64
import html
import sys
from datetime import datetime, time, timezone
from pathlib import Path

import altair as alt
import httpx
import pandas as pd
import streamlit as st

# Permet d'importer le package "common" depuis la racine du projet
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from common.thresholds import (  # noqa: E402
    PRESSURE_ALERT_MAX,
    PRESSURE_ALERT_MIN,
    TEMP_ALERT_MAX,
    VIBRATION_ALERT_MAX,
)


# =====================================================================
# 1. CONFIGURATION
# =====================================================================

st.set_page_config(
    page_title="Supervision industrielle · P14 Industrial IoT",
    page_icon=":material/precision_manufacturing:",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_URL = "http://127.0.0.1:8000"
MACHINE_IDS = [f"M{i:02d}" for i in range(1, 21)]

# Capteurs : libellé, unité et seuils réels (None = pas de seuil)
SENSORS = {
    "temperature": {"label": "Température", "short": "Temp.", "unit": "°C",
                    "min": None, "max": TEMP_ALERT_MAX, "icon": "thermo"},
    "pressure": {"label": "Pression", "short": "Pression", "unit": "bar",
                 "min": PRESSURE_ALERT_MIN, "max": PRESSURE_ALERT_MAX, "icon": "gauge"},
    "vibration": {"label": "Vibration", "short": "Vibr.", "unit": "mm/s",
                  "min": None, "max": VIBRATION_ALERT_MAX, "icon": "wave"},
}

STATUS_LABELS = {"RUNNING": "En marche", "STOPPED": "À l'arrêt"}

# Clair : bleu marine et cyan ; sombre : couleurs système Apple
PALETTES = {
    "light": {
        "bg": "#F3F6FC", "card": "#FFFFFF", "sidebar": "#002060",
        "border": "rgba(0,32,96,0.10)", "text": "#002060", "text2": "#52617F",
        "fill": "rgba(0,32,96,0.06)", "grid": "rgba(0,32,96,0.08)",
        "shadow": "0 1px 2px rgba(0,32,96,0.04), 0 4px 14px rgba(0,32,96,0.05)",
        "blue": "#0066CC", "green": "#34C759", "red": "#FF3B30",
        "orange": "#FF9500", "gray": "#8E8E93",
        "blue_t": "#005BB5", "green_t": "#1B7431", "red_t": "#C40012",
        "orange_t": "#A84600", "accent": "#00B0F0",
    },
    "dark": {
        "bg": "#0E1117", "card": "#191B22", "sidebar": "#13151B",
        "border": "rgba(255,255,255,0.08)", "text": "#F5F5F7", "text2": "#98989D",
        "fill": "rgba(255,255,255,0.07)", "grid": "rgba(255,255,255,0.08)",
        "shadow": "0 1px 2px rgba(0,0,0,0.5)",
        "blue": "#0A84FF", "green": "#30D158", "red": "#FF453A",
        "orange": "#FF9F0A", "gray": "#8E8E93",
        "blue_t": "#409CFF", "green_t": "#30D158", "red_t": "#FF6961",
        "orange_t": "#FFB340",
    },
}

# Icônes vectorielles (style trait fin, en partie dérivées de Lucide)
ICONS = {
    "chart": '<path d="M3 3v18h18"/><path d="M8 17v-5M13 17V7M18 17v-8"/>',
    "x": '<circle cx="12" cy="12" r="9"/><path d="m15 9-6 6M9 9l6 6"/>',
    "alert": '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>'
             '<path d="M12 9v4M12 17h.01"/>',
    "machine_alert": '<path d="M3 21V10l5 3v-3l5 3h8v8z"/><path d="M8 17h.01M12.5 17h.01M17 17h.01"/>'
                     '<path d="M18 2v4M18 9h.01"/>',
    "machine_ok": '<path d="M3 21V10l5 3v-3l5 3h8v8z"/><path d="M8 17h.01M12.5 17h.01M17 17h.01"/>'
                  '<path d="m15 6 2 2 4-4"/>',
    "thermo": '<path d="M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0z"/><path d="M11.5 8v9"/>',
    "gauge": '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
    "wave": '<path d="M2 12c1.7-7 3.3-7 5 0s3.3 7 5 0 3.3-7 5 0 3.3 7 5 0"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12 2.5 2.5 5-5"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "db": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5"/>'
          '<path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3"/>',
}

# Logo : usine connectée (toiture en dents de scie, cheminée et ondes de signal)
LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0" stop-color="#2F8CFF"/><stop offset="1" stop-color="#0057F0"/></linearGradient></defs>'
    '<rect width="64" height="64" rx="15" fill="url(#g)"/>'
    '<path d="M12 51V34l11 7v-7l11 7h6l1.5-13h6L50 51z" fill="#fff" stroke="#fff" '
    'stroke-width="2" stroke-linejoin="round"/>'
    '<path d="M18 46h4M27 46h4M36 46h4" stroke="#0A62F5" stroke-width="4"/>'
    '<circle cx="44.5" cy="21.5" r="2.4" fill="#fff"/>'
    '<path d="M39.2 17.1a7 7 0 0 1 10.6 0M34.9 13.4a12.5 12.5 0 0 1 19.2 0" '
    'fill="none" stroke="#fff" stroke-width="2.8" stroke-linecap="round"/></svg>'
)


def svg_uri(svg: str) -> str:
    """Encode un SVG en URI base64 : st.html supprime les balises <svg> en ligne."""
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def icon(name: str, size: int = 16) -> str:
    """Renvoie une icône qui hérite de la couleur du texte (SVG utilisé comme masque CSS)."""
    uri = svg_uri('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
                  'stroke="#000" stroke-width="2" stroke-linecap="round" '
                  f'stroke-linejoin="round">{ICONS[name]}</svg>')
    mask = f"url({uri}) center / contain no-repeat"
    return (f'<span class="iot-svg" aria-hidden="true" style="width:{size}px;height:{size}px;'
            f'-webkit-mask:{mask};mask:{mask}"></span>')


def logo(size: int) -> str:
    """Renvoie le logo du projet à la taille demandée (en pixels)."""
    return (f'<img class="iot-logo" src="{svg_uri(LOGO_SVG)}" width="{size}" height="{size}" '
            f'alt="Logo Industrial IoT">')


# =====================================================================
# 2. STYLE (CSS)
# =====================================================================

def current_palette() -> dict:
    """Choisit la palette selon le thème actif de Streamlit (clair par défaut)."""
    try:
        theme = st.context.theme.type
    except Exception:
        theme = None
    return PALETTES["dark" if theme == "dark" else "light"]

PAL = current_palette()

BASE_CSS = """
:root {
  --font: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", "Inter",
          "Helvetica Neue", Arial, sans-serif;
  --radius: 16px;
}

/* Fond, police système et largeur maximale du contenu */
.stApp { background: var(--bg); }
.stApp, .stApp p, .stApp label, .stApp button, .stApp input, .stApp textarea {
  font-family: var(--font);
}
.block-container { max-width: 1440px; padding-top: 5rem; padding-bottom: 3rem; }
[data-testid="stSidebar"] { background: var(--sidebar); border-right: 1px solid var(--border); }
[data-testid="stDecoration"] { display: none; }

/* Pas d'effet "grisé" pendant les actualisations automatiques */
[data-stale="true"] { opacity: 1 !important; transition: none !important; }

/* Champs de saisie lisibles sur le fond gris clair */
.stApp [data-baseweb="select"] > div,
.stApp [data-baseweb="input"] > div { background: var(--card); border-color: var(--border); }

/* Retour tactile immédiat sur les boutons */
.stApp button { transition: transform 120ms ease-out; }
.stApp button:active { transform: scale(0.97); }

/* Conteneurs Streamlit créés avec key="card-..." -> style carte */
.stApp [class*="st-key-card"] {
  background: var(--card); border: 1px solid var(--border);
  border-radius: var(--radius); box-shadow: var(--shadow); padding: 18px 20px 14px;
}

/* ---------- Composants personnalisés (préfixe iot-) ---------- */
.iot { font-family: var(--font); color: var(--text); }
.iot-card {
  background: var(--card); border: 1px solid var(--border);
  border-radius: var(--radius); box-shadow: var(--shadow); padding: 18px 20px;
}
.iot-muted { color: var(--text2); }
.iot-num { font-variant-numeric: tabular-nums; }

/* En-tête */
.iot-header { display: flex; justify-content: space-between; align-items: flex-end;
  gap: 20px; flex-wrap: wrap; padding-bottom: 20px; border-bottom: 1px solid var(--border); }
.iot-brand { display: flex; align-items: center; gap: 14px; }
.iot-logo { display: block; flex-shrink: 0; }
.iot-svg { display: inline-block; flex-shrink: 0; background: currentColor; }
.iot-eyebrow { font-size: 12px; font-weight: 600; letter-spacing: .06em;
  text-transform: uppercase; color: var(--text2); }
.iot-title { font-size: 32px; font-weight: 700; letter-spacing: -.025em; line-height: 1.1; }
.iot-sub { font-size: 14px; color: var(--text2); margin-top: 4px; }
.iot-chips { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }

/* Pastilles (chips) et badges sémantiques */
.iot-chip { display: inline-flex; align-items: center; gap: 7px; height: 28px; padding: 0 12px;
  border-radius: 999px; background: var(--fill); font-size: 13px; font-weight: 500;
  color: var(--text); white-space: nowrap; }
.iot-badge { display: inline-flex; align-items: center; gap: 5px; padding: 2px 9px;
  border-radius: 999px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.c-blue   { color: var(--blue_t);   background: color-mix(in srgb, var(--blue) 12%, transparent); }
.c-green  { color: var(--green_t);  background: color-mix(in srgb, var(--green) 14%, transparent); }
.c-red    { color: var(--red_t);    background: color-mix(in srgb, var(--red) 12%, transparent); }
.c-orange { color: var(--orange_t); background: color-mix(in srgb, var(--orange) 14%, transparent); }
.c-gray   { color: var(--text2);    background: var(--fill); }

/* Point d'état, avec halo discret pour "en direct" */
.iot-dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor;
  display: inline-block; position: relative; flex-shrink: 0; }
.iot-dot.live::after { content: ""; position: absolute; inset: 0; border-radius: 50%;
  background: currentColor; animation: iot-ping 2.4s cubic-bezier(0, 0, .2, 1) infinite; }
@keyframes iot-ping { 0% { transform: scale(1); opacity: .5; } 70%, 100% { transform: scale(2.6); opacity: 0; } }

/* Titres de section */
.iot-section { display: flex; justify-content: space-between; align-items: flex-end;
  gap: 12px; flex-wrap: wrap; margin-top: 8px; }
.iot-section-title { font-size: 21px; font-weight: 600; letter-spacing: -.015em; }
.iot-section-sub { font-size: 13.5px; color: var(--text2); margin-top: 2px; }

/* Indicateurs principaux (KPI) */
.iot-grid { display: grid; gap: 14px; }
.iot-kpis { grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); }
.iot-kpi-label { display: flex; align-items: center; gap: 9px; font-size: 13.5px;
  font-weight: 500; color: var(--text2); }
.iot-ico { width: 28px; height: 28px; border-radius: 8px; display: grid; place-items: center; }
.iot-kpi-value { font-size: 34px; font-weight: 600; letter-spacing: -.025em; line-height: 1.1;
  margin-top: 12px; font-variant-numeric: tabular-nums; }
.iot-kpi-foot { font-size: 12.5px; color: var(--text2); margin-top: 6px; }

/* Grille des 20 machines */
.iot-fleet { grid-template-columns: repeat(auto-fill, minmax(178px, 1fr)); gap: 12px; }
.iot-m { padding: 14px 16px; border-radius: 14px; }
.iot-m.is-alert { border-color: color-mix(in srgb, var(--red) 45%, transparent);
  background: color-mix(in srgb, var(--red) 5%, var(--card)); }
.iot-m.is-empty { box-shadow: none; background: transparent; border-style: dashed; }
.iot-m-head { display: flex; justify-content: space-between; align-items: center; }
.iot-m-id { font-size: 17px; font-weight: 600; letter-spacing: -.01em; }
.iot-m-status { display: flex; align-items: center; gap: 7px; font-size: 12.5px;
  color: var(--text2); margin: 6px 0 10px; }
.iot-m-row { display: flex; justify-content: space-between; font-size: 13px; padding: 3px 0; }
.iot-m-row span:first-child { color: var(--text2); }
.iot-m-row .v { font-weight: 500; font-variant-numeric: tabular-nums; }
.iot-m-row .v small { color: var(--text2); font-weight: 400; margin-left: 2px; }
.iot-out { color: var(--red_t) !important; font-weight: 600 !important; }
.iot-m-foot { font-size: 11.5px; color: var(--text2); margin-top: 8px; padding-top: 8px;
  border-top: 1px solid var(--border); font-variant-numeric: tabular-nums; }

/* Cartes capteur (détail machine) */
.iot-sensors { grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
.iot-sensor.is-out { border-color: color-mix(in srgb, var(--red) 45%, transparent);
  background: color-mix(in srgb, var(--red) 5%, var(--card)); }
.iot-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.iot-big { font-size: 38px; font-weight: 600; letter-spacing: -.03em; line-height: 1.1;
  margin-top: 14px; font-variant-numeric: tabular-nums; }
.iot-big small { font-size: 17px; font-weight: 500; color: var(--text2); margin-left: 4px; letter-spacing: 0; }
.iot-note { font-size: 12.5px; color: var(--text2); margin-top: 6px; }
.iot-kv { display: flex; justify-content: space-between; font-size: 13px; padding: 7px 0;
  border-bottom: 1px solid var(--border); }
.iot-kv:last-child { border-bottom: none; }
.iot-kv span:first-child { color: var(--text2); }
.iot-kv span:last-child { font-weight: 500; font-variant-numeric: tabular-nums; }

/* Bandeau d'état */
.iot-banner { display: flex; align-items: center; gap: 12px; padding: 12px 16px;
  border-radius: 12px; font-size: 14px; font-weight: 500; }

/* Liste d'alertes (flux temps réel) */
.iot-list-row { display: grid; grid-template-columns: 14px 60px 1fr auto auto; gap: 12px;
  align-items: center; padding: 10px 2px; border-bottom: 1px solid var(--border); font-size: 13.5px; }
.iot-list-row:last-child { border-bottom: none; }

@media (prefers-reduced-motion: reduce) {
  .iot-dot.live::after { animation: none; }
  .stApp button:active { transform: none; }
}
"""


# Thème clair uniquement : sidebar bleu marine et widgets bleus.
# Le rouge par défaut de Streamlit est remplacé, il reste réservé aux alertes.
LIGHT_CSS = """
[data-testid="stHeader"] { background: var(--bg); }
[data-testid="stMain"] [data-testid="stWidgetLabel"] p { color: var(--text) !important; }

/* Points d'état : vert, orange et rouge francs (le texte garde une teinte plus foncée, lisible) */
.c-green .iot-dot, .iot-dot[style*="green_t"] { color: var(--green) !important; }
.c-orange .iot-dot, .iot-dot[style*="orange_t"] { color: var(--orange) !important; }
.c-red .iot-dot { color: var(--red) !important; }

/* Accents cyan */
.iot-header { position: relative; }
.iot-header::after { content: ""; position: absolute; left: 0; bottom: -1px; width: 72px;
  height: 3px; border-radius: 2px; background: var(--accent); }
.iot-section-title { display: flex; align-items: center; gap: 10px; }
.iot-section-title::before { content: ""; width: 4px; height: 20px; border-radius: 2px;
  background: var(--accent); }

/* Sidebar : textes et icônes blancs */
[data-testid="stSidebar"] { --text: #FFFFFF; --text2: #B9CCEB; color: #FFFFFF; }
[data-testid="stSidebar"] :is(h3, label, p, span, button, input) { color: #FFFFFF !important; }
[data-testid="stSidebar"] [data-testid="stTooltipIcon"] svg { stroke: #B9CCEB !important; }
[data-testid="stSidebar"] [data-testid="stHeadingDivider"] { background: var(--accent) !important; }
[data-testid="stSidebar"] :is([data-testid="stSelectbox"] [role="group"], [data-testid="stDateInputField"]) {
  background: #0D3479 !important; border-color: rgba(255,255,255,0.35) !important; }
[data-testid="stSidebar"] :is([data-testid="stSelectbox"] [role="group"], [data-testid="stDateInputField"]):is(:hover, :focus-within) {
  border-color: var(--accent) !important; }
[data-testid="stSidebar"] [data-testid="stDateInputField"] [role="group"] { background: transparent !important; }
[data-testid="stSidebar"] [role="spinbutton"]:focus { background: var(--accent) !important; color: #002060 !important; }
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] {
  background: #0066CC !important; border-color: #0066CC !important; }
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover {
  background: #0057AD !important; border-color: var(--accent) !important; }
[data-testid="stSidebar"] [data-testid="stCheckbox"] label > div:not([data-testid]) { background: #5B76A8 !important; }
[data-testid="stSidebar"] [data-testid="stCheckbox"] label[data-selected="true"] > div:not([data-testid]) {
  background: var(--accent) !important; }
[data-testid="stSidebar"] [data-testid="stCheckbox"] label > div:not([data-testid]) > div { background: #FFFFFF !important; }

/* Onglets */
[data-testid="stTab"], [data-testid="stTab"] * { color: var(--text2) !important; }
[data-testid="stTab"]:is(:hover, [aria-selected="true"]),
[data-testid="stTab"]:is(:hover, [aria-selected="true"]) * { color: #0066CC !important; }
[data-testid="stTab"][aria-selected="true"] > div[data-rac] { background: #0066CC !important; }

/* Boutons segmentés, boutons et dépliants */
[data-testid="stButtonGroup"] button { color: var(--text) !important; background: #FFFFFF !important;
  border-color: rgba(0,32,96,0.20) !important; }
[data-testid="stButtonGroup"] button * { color: inherit !important; }
[data-testid="stButtonGroup"] button:hover { color: #0066CC !important; border-color: #0066CC !important; }
[data-testid="stButtonGroup"] button:is([aria-checked="true"], [aria-pressed="true"], [data-selected="true"]) {
  color: #FFFFFF !important; background: #0066CC !important; border-color: #0066CC !important; }
[data-testid="stMain"] [data-testid="stDownloadButton"] button { color: #0066CC !important;
  background: #FFFFFF !important; border-color: rgba(0,102,204,0.45) !important; }
[data-testid="stMain"] [data-testid="stDownloadButton"] button * { color: inherit !important; }
[data-testid="stMain"] [data-testid="stDownloadButton"] button:hover { background: #E8F1FB !important;
  border-color: #0066CC !important; }
[data-testid="stExpander"] details { background: #FFFFFF; border-color: var(--border) !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color: var(--text) !important; }
[data-testid="stExpander"] summary:hover, [data-testid="stExpander"] summary:hover * { color: #0066CC !important; }

/* Curseur : le dégradé de la piste est généré par Streamlit, sa teinte est convertie en bleu */
[data-testid="stSlider"] [role="group"] > div > div:first-child { filter: hue-rotate(218deg) saturate(2.7) brightness(0.8); }
[data-testid="stSlider"] [role="group"] > div > div[data-rac] { background: #0066CC !important; }
[data-testid="stSliderThumbValue"], [data-testid="stSliderThumbValue"] * { color: #0066CC !important; }

/* Multisélection, listes déroulantes et calendrier */
[data-testid="stMain"] [data-testid="stMultiSelect"] [role="group"] { background: #FFFFFF !important;
  border-color: rgba(0,32,96,0.20) !important; }
[data-testid="stMain"] [data-testid="stMultiSelect"] [role="group"]:focus-within { border-color: #0066CC !important; }
[data-testid="stSelectboxVirtualDropdown"], [data-testid="stMultiSelectVirtualDropdown"],
[data-testid="stDateInputCalendar"] { background: #FFFFFF !important; color: #002060 !important; }
[role="option"] { color: #002060 !important; }
[role="option"]:is([data-focused="true"], [data-hovered="true"]) > div { background: #EEF4FC !important; }
[role="option"][aria-selected="true"] > div { background: #D9E8F8 !important; font-weight: 600; }
[data-testid="stDateInputCalendar"] [data-today="true"] { text-decoration-color: #00B0F0 !important; }
[data-testid="stMultiSelectTagsContainer"] [data-tag] { background: #0066CC !important; color: #FFFFFF !important; }
[data-testid="stDateInputCalendar"] [role="gridcell"] [data-selected="true"] {
  background: #0066CC !important; color: #FFFFFF !important; }

/* Focus clavier visible */
.stApp :is(button, [role="tab"], summary):focus-visible { outline: 2px solid var(--accent) !important;
  outline-offset: 2px; box-shadow: none !important; }
"""


def inject_css() -> None:
    """Injecte les variables de couleur du thème puis la feuille de style."""
    variables = "".join(f"--{name}: {value};" for name, value in PAL.items())
    theme_css = LIGHT_CSS if PAL is PALETTES["light"] else ""
    st.html(f"<style>:root {{ {variables} }}\n{BASE_CSS}{theme_css}</style>")


inject_css()
alt.data_transformers.disable_max_rows()


# =====================================================================
# 3. COMMUNICATION AVEC FASTAPI
# =====================================================================

@st.cache_resource
def http_client() -> httpx.Client:
    """Client HTTP partagé (connexions réutilisées = plus rapide)."""
    return httpx.Client(base_url=API_URL, timeout=8)


@st.cache_data(ttl=4, show_spinner=False)
def api_get(endpoint: str, params: dict | None = None) -> tuple[dict | None, str | None]:
    """
    Appelle une route GET de l'API.
    Renvoie (données, None) en cas de succès,
    (None, None) si la ressource n'existe pas (404),
    (None, message) en cas d'erreur.
    """
    try:
        response = http_client().get(endpoint, params=params)
    except httpx.HTTPError:
        return None, f"API injoignable ({API_URL}). Vérifiez que FastAPI est démarré."

    if response.status_code == 404:
        return None, None

    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", "")
        except ValueError:
            detail = response.text[:200]
        return None, f"Erreur {response.status_code} : {detail}"

    return response.json(), None


def refresh_now() -> None:
    """Vide le cache pour forcer de nouvelles requêtes à l'API."""
    st.cache_data.clear()


# =====================================================================
# 4. FONCTIONS UTILITAIRES
# =====================================================================

def to_float(value) -> float | None:
    """Convertit une valeur (souvent une chaîne Redis) en float."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def fr_num(value, digits: int = 2) -> str:
    """Formate un nombre à la française : 1 234,56."""
    number = to_float(value)
    if number is None:
        return "—"
    return f"{number:,.{digits}f}".replace(",", " ").replace(".", ",")


def fr_int(value) -> str:
    """Formate un entier avec séparateur de milliers : 5 040."""
    return f"{int(value):,}".replace(",", " ")


def iso_time(iso: str | None) -> str:
    """Extrait l'heure HH:MM:SS d'une date ISO 8601 (ex. 2026-12-03T09:00:00Z)."""
    return iso[11:19] if iso and len(iso) >= 19 else "—"


def iso_date(iso: str | None) -> str:
    """Convertit 2026-12-03T... en 03/12/2026."""
    if not iso or len(iso) < 10:
        return "—"
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"


def is_out(sensor: str, value) -> bool:
    """Vrai si la valeur dépasse un seuil réel (mêmes règles que alert_engine)."""
    number = to_float(value)
    if number is None:
        return False
    cfg = SENSORS[sensor]
    too_high = cfg["max"] is not None and number > cfg["max"]
    too_low = cfg["min"] is not None and number < cfg["min"]
    return too_high or too_low


def threshold_text(sensor: str) -> str:
    """Décrit le seuil d'un capteur en français."""
    cfg = SENSORS[sensor]
    if cfg["min"] is not None:
        return f"Plage admise : {fr_num(cfg['min'], 1)} – {fr_num(cfg['max'], 1)} {cfg['unit']}"
    return f"Seuil critique : &gt; {fr_num(cfg['max'], 1)} {cfg['unit']}"


def esc(value) -> str:
    """Échappe une valeur avant de l'insérer dans du HTML."""
    return html.escape(str(value))


def section(title: str, subtitle: str = "", right: str = "") -> None:
    """Affiche un titre de section avec sous-titre et éléments à droite."""
    st.html(
        f'<div class="iot iot-section"><div>'
        f'<div class="iot-section-title">{title}</div>'
        f'<div class="iot-section-sub">{subtitle}</div></div>'
        f'<div class="iot-chips">{right}</div></div>'
    )


def chip(text: str, color: str = "gray", dot: bool = False, live: bool = False) -> str:
    """Petite pastille colorée (vert, rouge, orange, bleu ou gris)."""
    dot_html = f'<span class="iot-dot{" live" if live else ""}"></span>' if dot else ""
    return f'<span class="iot-chip c-{color}">{dot_html}{text}</span>'


def badge(text: str, color: str) -> str:
    return f'<span class="iot-badge c-{color}">{text}</span>'


def show_error(message: str) -> None:
    st.error(message, icon=":material/cloud_off:")


def sort_by_stream(df: pd.DataFrame, time_col: str) -> pd.DataFrame:
    """
    Trie chronologiquement. Pour un même timestamp, l'ordre est donné par
    le stream_id Redis "millisecondes-séquence" : aucune mesure n'est perdue.
    """
    parts = df["stream_id"].astype(str).str.split("-", expand=True)
    df = df.assign(_ms=pd.to_numeric(parts[0], errors="coerce"),
                   _seq=pd.to_numeric(parts[1], errors="coerce"))
    df = df.sort_values([time_col, "_ms", "_seq"]).drop(columns=["_ms", "_seq"])
    return df.reset_index(drop=True)


# =====================================================================
# 5. BARRE LATÉRALE (filtres globaux)
# =====================================================================

today_utc = datetime.now(timezone.utc).date()

with st.sidebar:
    st.html(
        f'<div class="iot iot-brand" style="margin:4px 0 6px">'
        f'{logo(38)}'
        f'<div><div style="font-weight:600;font-size:15px">Industrial IoT</div>'
        f'<div class="iot-muted" style="font-size:12.5px">Projet P14 · Supervision</div></div></div>'
    )

    st.subheader("Filtres", divider="gray")
    machine = st.selectbox("Machine", MACHINE_IDS, index=4,
                           help="Utilisée pour le détail et l'historique.")
    day = st.date_input("Date de consultation (UTC)", value=today_utc,
                        max_value=today_utc, format="DD/MM/YYYY")

    st.subheader("Actualisation", divider="gray")
    auto_refresh = st.toggle("Actualisation automatique", value=True,
                             help="Données temps réel toutes les 10 s, historique toutes les 30 s.")
    st.button("Actualiser maintenant", icon=":material/refresh:",
              on_click=refresh_now, width="stretch")

LIVE_REFRESH = "10s" if auto_refresh else None
HISTORY_REFRESH = "30s" if auto_refresh else None


# =====================================================================
# 6. EN-TÊTE ET INDICATEURS PRINCIPAUX
# =====================================================================

def kpi_card(label: str, value: str, foot: str, icon_name: str, color: str) -> str:
    return (
        f'<div class="iot-card">'
        f'<div class="iot-kpi-label"><span class="iot-ico c-{color}">{icon(icon_name)}</span>{label}</div>'
        f'<div class="iot-kpi-value">{value}</div>'
        f'<div class="iot-kpi-foot">{foot}</div></div>'
    )


@st.fragment(run_every=LIVE_REFRESH)
def header_and_kpis() -> None:
    health, health_error = api_get("/health")
    now = datetime.now(timezone.utc).strftime("%H:%M:%S")

    # Pastilles d'état des services
    if health:
        chips = chip("API opérationnelle", "green", dot=True, live=True)
        redis_ok = health.get("redis") == "connected"
        chips += chip(f'Redis {"connecté" if redis_ok else esc(health.get("redis", "inconnu"))}',
                      "green" if redis_ok else "red", dot=True)
        chips += chip(f'{icon("db", 14)} Historique : {esc(health.get("history_backend", "inconnu")).capitalize()}',
                      "blue")
    else:
        chips = chip("API indisponible", "red", dot=True)
    chips += chip(f'{icon("clock", 14)} Actualisé à {now} UTC', "gray")

    st.html(
        f'<div class="iot iot-header">'
        f'<div class="iot-brand">{logo(50)}<div>'
        f'<div class="iot-eyebrow">Industrial IoT · P14</div>'
        f'<div class="iot-title">Supervision industrielle</div>'
        f'<div class="iot-sub">Parc de 20 machines · temps réel Redis et historique Cassandra · '
        f'toutes les heures sont en UTC</div></div></div>'
        f'<div class="iot-chips">{chips}</div></div>'
    )

    if health_error:
        show_error(health_error)
        return

    stats, stats_error = api_get("/stats")
    if stats_error or not stats:
        show_error(stats_error or "Statistiques indisponibles.")
        return

    processed = stats.get("processed", 0)
    rejected = stats.get("rejected", 0)
    received = processed + rejected
    in_alert = stats.get("machines_in_alert", 0)
    reject_rate = fr_num(100 * rejected / received, 1) if received else "0,0"

    cards = [
        kpi_card("Mesures traitées", fr_int(processed),
                 "Validées puis enregistrées", "chart", "blue"),
        kpi_card("Mesures rejetées", fr_int(rejected),
                 f"{reject_rate} % des mesures reçues", "x",
                 "orange" if rejected else "gray"),
        kpi_card("Alertes détectées", fr_int(stats.get("alerts", 0)),
                 "Cumul des dépassements de seuil", "alert", "red" if stats.get("alerts") else "gray"),
        kpi_card("Machines en alerte", f'{in_alert}<span class="iot-muted" style="font-size:20px"> / 20</span>',
                 "Anomalie active en ce moment" if in_alert else "Aucune anomalie active",
                 "machine_alert" if in_alert else "machine_ok", "red" if in_alert else "green"),
    ]
    st.html(f'<div class="iot iot-grid iot-kpis">{"".join(cards)}</div>')


# =====================================================================
# 7. ONGLET « PARC MACHINES »
# =====================================================================

def machine_card(machine_id: str, state: dict | None) -> str:
    """Carte compacte d'une machine dans la grille du parc."""
    if not state:
        return (f'<div class="iot-card iot-m is-empty"><div class="iot-m-head">'
                f'<span class="iot-m-id">{machine_id}</span>{badge("Aucune donnée", "gray")}</div>'
                f'<div class="iot-m-status">Pas encore de mesure reçue</div></div>')

    alert = str(state.get("in_alert")) == "1"
    status = state.get("status", "")
    status_color = "green_t" if status == "RUNNING" else "orange_t"

    rows = ""
    for sensor, cfg in SENSORS.items():
        out_class = " iot-out" if is_out(sensor, state.get(sensor)) else ""
        rows += (f'<div class="iot-m-row"><span>{cfg["short"]}</span>'
                 f'<span class="v{out_class}">{fr_num(state.get(sensor))}<small>{cfg["unit"]}</small></span></div>')

    return (
        f'<div class="iot-card iot-m{" is-alert" if alert else ""}">'
        f'<div class="iot-m-head"><span class="iot-m-id">{esc(machine_id)}</span>'
        f'{badge("Alerte", "red") if alert else badge("Normal", "green")}</div>'
        f'<div class="iot-m-status"><span class="iot-dot" style="color:var(--{status_color})"></span>'
        f'{STATUS_LABELS.get(status, esc(status))}</div>'
        f'{rows}'
        f'<div class="iot-m-foot">Dernière mesure {iso_time(state.get("measured_at"))} UTC</div></div>'
    )


@st.fragment(run_every=LIVE_REFRESH)
def fleet_view() -> None:
    data, error = api_get("/machines")
    if error:
        show_error(error)
        return

    states = {m["machine_id"]: m for m in (data or {}).get("machines", [])}
    n_alert = sum(str(s.get("in_alert")) == "1" for s in states.values())
    n_run = sum(s.get("status") == "RUNNING" for s in states.values())
    n_stop = sum(s.get("status") == "STOPPED" for s in states.values())
    n_empty = len(MACHINE_IDS) - len(states)

    summary = (chip(f"{n_run} en marche", "green", dot=True)
               + chip(f"{n_stop} à l'arrêt", "orange", dot=True)
               + chip(f"{n_alert} en alerte", "red" if n_alert else "gray", dot=True))
    if n_empty:
        summary += chip(f"{n_empty} sans donnée", "gray")
    section("Vue globale du parc", "État courant des machines M01 à M20 (Redis)", summary)

    choice = st.segmented_control(
        "Filtrer les machines",
        options=["all", "alert", "running", "stopped"],
        format_func={"all": "Toutes", "alert": "En alerte",
                     "running": "En marche", "stopped": "À l'arrêt"}.get,
        default="all", required=True, key="fleet_filter", label_visibility="collapsed",
    )

    cards = []
    for machine_id in MACHINE_IDS:
        state = states.get(machine_id)
        if choice == "alert" and not (state and str(state.get("in_alert")) == "1"):
            continue
        if choice == "running" and not (state and state.get("status") == "RUNNING"):
            continue
        if choice == "stopped" and not (state and state.get("status") == "STOPPED"):
            continue
        cards.append(machine_card(machine_id, state))

    if cards:
        st.html(f'<div class="iot iot-grid iot-fleet">{"".join(cards)}</div>')
    else:
        st.info("Aucune machine ne correspond à ce filtre.", icon=":material/filter_alt_off:")

    # Tableau détaillé consultable et exportable
    if states:
        with st.expander("Tableau détaillé du parc", icon=":material/table_rows:"):
            df = pd.DataFrame(states.values()).sort_values("machine_id")
            for sensor in SENSORS:
                df[sensor] = pd.to_numeric(df[sensor], errors="coerce")
            df["etat"] = df["in_alert"].astype(str).map({"1": "Alerte", "0": "Normal"})
            df["status"] = df["status"].map(STATUS_LABELS).fillna(df["status"])
            st.dataframe(
                df[["machine_id", "etat", "status", "temperature", "pressure",
                    "vibration", "measured_at", "last_stream_id"]],
                hide_index=True,
                column_config={
                    "machine_id": "Machine", "etat": "État", "status": "Statut",
                    "temperature": st.column_config.NumberColumn("Température (°C)", format="%.2f"),
                    "pressure": st.column_config.NumberColumn("Pression (bar)", format="%.2f"),
                    "vibration": st.column_config.NumberColumn("Vibration (mm/s)", format="%.2f"),
                    "measured_at": "Dernière mesure (UTC)", "last_stream_id": "Dernier stream ID",
                },
            )
            st.download_button(
                "Exporter l'état du parc (CSV)", df.to_csv(index=False).encode("utf-8"),
                file_name=f"etat_parc_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.csv",
                mime="text/csv", icon=":material/download:", on_click="ignore",
            )


# =====================================================================
# 8. ONGLET « DÉTAIL MACHINE »
# =====================================================================

def sensor_card(sensor: str, value) -> str:
    cfg = SENSORS[sensor]
    out = is_out(sensor, value)
    state_badge = badge("Dépassement", "red") if out else badge("Dans la plage", "green")
    return (
        f'<div class="iot-card iot-sensor{" is-out" if out else ""}">'
        f'<div class="iot-row"><div class="iot-kpi-label">'
        f'<span class="iot-ico c-{"red" if out else "blue"}">{icon(cfg["icon"])}</span>{cfg["label"]}</div>'
        f'{state_badge}</div>'
        f'<div class="iot-big{" iot-out" if out else ""}">{fr_num(value)}<small>{cfg["unit"]}</small></div>'
        f'<div class="iot-note">{threshold_text(sensor)}</div></div>'
    )


@st.fragment(run_every=LIVE_REFRESH)
def machine_detail_view() -> None:
    state, error = api_get(f"/machines/{machine}")
    if error:
        show_error(error)
        return

    if not state:
        section(f"Machine {machine}", "Détail de l'état courant")
        st.info(f"Aucune donnée temps réel disponible pour {machine}.", icon=":material/info:")
        return

    alert = str(state.get("in_alert")) == "1"
    status = state.get("status", "")
    right = (badge("En alerte", "red") if alert else badge("Normal", "green")) + " " + \
        badge(STATUS_LABELS.get(status, esc(status)), "green" if status == "RUNNING" else "orange")
    section(f"Machine {esc(machine)}", "Dernière mesure reçue (Redis)", right)

    # Bandeau : liste des capteurs hors seuil
    out_sensors = [SENSORS[s]["label"].lower() for s in SENSORS if is_out(s, state.get(s))]
    if alert:
        detail = ", ".join(out_sensors) if out_sensors else "signalée par le moteur d'alertes"
        st.html(f'<div class="iot iot-banner c-red">{icon("alert", 18)}'
                f'Machine en alerte — dépassement de seuil : {detail}.</div>')

    info_card = (
        '<div class="iot-card"><div class="iot-kpi-label">'
        f'<span class="iot-ico c-gray">{icon("clock")}</span>Dernière mesure</div>'
        '<div style="margin-top:10px">'
        f'<div class="iot-kv"><span>Date</span><span>{iso_date(state.get("measured_at"))}</span></div>'
        f'<div class="iot-kv"><span>Heure</span><span>{iso_time(state.get("measured_at"))} UTC</span></div>'
        f'<div class="iot-kv"><span>Stream ID</span><span>{esc(state.get("last_stream_id", "—"))}</span></div>'
        '</div></div>'
    )
    cards = "".join(sensor_card(s, state.get(s)) for s in SENSORS) + info_card
    st.html(f'<div class="iot iot-grid iot-sensors">{cards}</div>')

    # Dernières mesures enregistrées dans Cassandra
    section("Dernières mesures enregistrées",
            f"10 mesures les plus récentes du {day:%d/%m/%Y} · valeurs hors seuil en rouge")
    history, h_error = api_get(f"/history/{machine}", {"day": str(day), "limit": 10})
    if h_error:
        show_error(h_error)
        return
    rows = (history or {}).get("measurements", [])
    if not rows:
        st.info("Aucune mesure enregistrée pour cette date.", icon=":material/info:")
        return

    df = pd.DataFrame(rows)
    df["heure"] = df["measured_at"].map(iso_time)
    df["status"] = df["status"].map(STATUS_LABELS).fillna(df["status"])

    def highlight(column: pd.Series) -> list[str]:
        return [f"color: {PAL['red_t']}; font-weight: 600" if is_out(column.name, v) else ""
                for v in column]

    styled = (df[["heure", "temperature", "pressure", "vibration", "status", "stream_id"]]
              .style.apply(highlight, subset=list(SENSORS)).format(precision=2))
    with st.container(key="card-last-measures"):
        st.dataframe(styled, hide_index=True, column_config={
            "heure": "Heure (UTC)", "temperature": "Température (°C)",
            "pressure": "Pression (bar)", "vibration": "Vibration (mm/s)",
            "status": "Statut", "stream_id": "Stream ID",
        })


# =====================================================================
# 9. ONGLET « HISTORIQUE CASSANDRA »
# =====================================================================

def sensor_chart(df: pd.DataFrame, sensor: str, x_mode: str) -> alt.LayerChart:
    """
    Courbe d'un capteur avec seuils, survol précis et zoom horizontal.
    x_mode = "time" (horodatage UTC) ou "order" (ordre de réception).
    """
    cfg = SENSORS[sensor]
    title = f'{cfg["label"]} ({cfg["unit"]})'
    axis_style = dict(grid=False, labelColor=PAL["text2"], titleColor=PAL["text2"],
                      tickColor=PAL["grid"], domainColor=PAL["grid"])

    if x_mode == "order":
        x = alt.X("ordre:Q", title="Ordre de réception (n° de mesure)",
                  axis=alt.Axis(format="d", **axis_style))
    else:
        # Secondes affichées si la période couverte est courte (< 10 min)
        span = (df["measured_at"].iloc[-1] - df["measured_at"].iloc[0]).total_seconds()
        x = alt.X("measured_at:T", title=None, scale=alt.Scale(type="utc"),
                  axis=alt.Axis(format="%H:%M:%S" if span < 600 else "%H:%M", **axis_style))
    y = alt.Y(f"{sensor}:Q", title=cfg["unit"], scale=alt.Scale(zero=False, nice=True),
              axis=alt.Axis(gridColor=PAL["grid"], labelColor=PAL["text2"],
                            titleColor=PAL["text2"], domain=False, ticks=False, tickCount=5))
    base = alt.Chart(df).encode(x=x)

    # Survol : point le plus proche ; zoom/déplacement horizontal à la souris
    hover = alt.selection_point(fields=["ordre"], nearest=True, on="pointerover",
                                clear="pointerout", empty=False)
    zoom = alt.selection_interval(bind="scales", encodings=["x"])

    line = base.mark_line(strokeWidth=1.6, color=PAL["blue"], interpolate="monotone").encode(
        y=y, order="ordre:Q").add_params(zoom)

    # Mesures hors seuil mises en évidence en rouge
    condition = []
    if cfg["max"] is not None:
        condition.append(f"datum.{sensor} > {cfg['max']}")
    if cfg["min"] is not None:
        condition.append(f"datum.{sensor} < {cfg['min']}")
    out_points = base.mark_circle(size=26, color=PAL["red"], opacity=0.9).encode(y=y) \
        .transform_filter(" || ".join(condition))

    # Lignes de seuil réelles
    limits = [v for v in (cfg["min"], cfg["max"]) if v is not None]
    th_df = pd.DataFrame({"seuil": limits,
                          "label": [f"Seuil {fr_num(v, 1)} {cfg['unit']}" for v in limits]})
    rules = alt.Chart(th_df).mark_rule(color=PAL["red"], strokeDash=[5, 4], strokeWidth=1.2,
                                       opacity=0.8).encode(y="seuil:Q")
    labels = alt.Chart(th_df).mark_text(align="left", dx=6, dy=-7, fontSize=11, fontWeight=600,
                                        color=PAL["red_t"]).encode(y="seuil:Q", text="label:N",
                                                                   x=alt.value(0))

    # Éléments de survol : ligne verticale, point actif et zones invisibles d'infobulle
    hover_rule = base.mark_rule(color=PAL["text2"], strokeWidth=1, opacity=0.5) \
        .transform_filter(hover)
    hover_point = base.mark_circle(size=70, color=PAL.get("accent", PAL["blue"]), stroke=PAL["card"],
                                   strokeWidth=2).encode(y=y).transform_filter(hover)
    selectors = base.mark_circle(size=140, opacity=0).encode(
        y=y,
        tooltip=[
            alt.Tooltip("horodatage:N", title="Horodatage (UTC)"),
            alt.Tooltip(f"{sensor}:Q", title=title, format=".2f"),
            alt.Tooltip("statut:N", title="Statut"),
            alt.Tooltip("stream_id:N", title="Stream ID"),
        ],
    ).add_params(hover)

    return alt.layer(rules, labels, line, out_points, hover_rule, hover_point, selectors) \
        .properties(height=210, background="transparent") \
        .configure_view(strokeWidth=0)


def chart_card(df: pd.DataFrame, sensor: str, x_mode: str) -> None:
    """Carte contenant le résumé chiffré et la courbe d'un capteur."""
    cfg = SENSORS[sensor]
    values = df[sensor]
    n_out = int(sum(is_out(sensor, v) for v in values))
    out_chip = chip(f"{n_out} dépassement{'s' if n_out > 1 else ''}", "red") if n_out \
        else chip("Aucun dépassement", "green")
    stats = (f'Min {fr_num(values.min())} · Moy {fr_num(values.mean())} · '
             f'Max {fr_num(values.max())} {cfg["unit"]}')

    with st.container(key=f"card-chart-{sensor}"):
        st.html(
            f'<div class="iot iot-row"><div class="iot-kpi-label" style="color:var(--text);font-size:15px">'
            f'<span class="iot-ico c-blue">{icon(cfg["icon"])}</span>{cfg["label"]}'
            f'<span class="iot-muted" style="font-weight:400">({cfg["unit"]})</span></div>'
            f'<div class="iot-chips"><span class="iot-muted iot-num" style="font-size:13px">{stats}</span>'
            f'{out_chip}</div></div>'
        )
        st.altair_chart(sensor_chart(df, sensor, x_mode), width="stretch")


@st.fragment(run_every=HISTORY_REFRESH)
def history_view() -> None:
    section(f"Historique de {esc(machine)}",
            f"Mesures enregistrées dans Cassandra le {day:%d/%m/%Y} · heures UTC")

    # Filtres : plage horaire et nombre maximal de mesures
    with st.container(key="card-history-filters"):
        col_time, col_limit = st.columns([3, 1], vertical_alignment="bottom")
        start_t, end_t = col_time.slider(
            "Plage horaire (UTC)", min_value=time(0, 0), max_value=time(23, 59),
            value=(time(0, 0), time(23, 59)), format="HH:mm", key="history_range",
        )
        limit = col_limit.segmented_control(
            "Mesures max", options=[500, 1000, 5000], default=5000,
            required=True, key="history_limit",
            format_func=lambda n: fr_int(n),
        )

    params = {"day": str(day), "limit": limit}
    if (start_t, end_t) != (time(0, 0), time(23, 59)):
        params["start"] = f"{day}T{start_t:%H:%M}:00Z"
        params["end"] = f"{day}T{end_t:%H:%M}:59Z"

    data, error = api_get(f"/history/{machine}", params)
    if error:
        show_error(error)
        return
    rows = (data or {}).get("measurements", [])
    if not rows:
        st.info("Aucune mesure disponible pour cette machine, cette date et cette plage horaire.",
                icon=":material/info:")
        return

    # Ordre chronologique : timestamp puis stream_id
    df = pd.DataFrame(rows)
    df["measured_at"] = pd.to_datetime(df["measured_at"], utc=True)
    df = sort_by_stream(df, "measured_at")
    df["ordre"] = range(len(df))
    df["horodatage"] = df["measured_at"].dt.strftime("%d/%m/%Y %H:%M:%S")
    df["statut"] = df["status"].map(STATUS_LABELS).fillna(df["status"])

    shared = int(df["measured_at"].duplicated(keep=False).sum())
    info = [chip(f"{fr_int(len(df))} mesures", "blue"),
            chip(f'{df["measured_at"].iloc[0]:%H:%M:%S} → {df["measured_at"].iloc[-1]:%H:%M:%S} UTC', "gray")]
    if shared:
        info.append(chip(f"{shared} mesures à horodatage partagé, conservées via le stream ID", "gray"))
    if len(df) >= limit:
        info.append(chip("Limite atteinte : mesures les plus récentes affichées", "orange"))
    # Axe horizontal : si la majorité des mesures partagent leur horodatage
    # (simulateur en rafale), l'ordre de réception est proposé par défaut
    if "history_axis" not in st.session_state:
        st.session_state.history_axis = "order" if shared > len(df) / 2 else "time"

    col_info, col_axis = st.columns([3, 1], vertical_alignment="center")
    col_info.html(f'<div class="iot iot-chips" style="justify-content:flex-start">{"".join(info)}</div>')
    x_mode = col_axis.segmented_control(
        "Axe horizontal", options=["time", "order"], required=True, key="history_axis",
        format_func={"time": "Horodatage", "order": "Ordre de réception"}.get,
    )

    for sensor in SENSORS:
        chart_card(df, sensor, x_mode)
    st.caption("Survolez une courbe pour le détail d'une mesure · molette ou glisser pour zoomer "
               "horizontalement · double-clic pour réinitialiser.")

    # Tableau et export CSV (mêmes colonnes que l'API, ordre chronologique)
    export = df.assign(measured_at=df["measured_at"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"))
    export = export[["machine_id", "day", "measured_at", "stream_id",
                     "temperature", "pressure", "vibration", "status"]]
    col_table, col_csv = st.columns([3, 1], vertical_alignment="center")
    with col_table:
        with st.expander("Mesures détaillées", icon=":material/table_rows:"):
            st.dataframe(export, hide_index=True, column_config={
                "machine_id": "Machine", "day": "Jour", "measured_at": "Horodatage (UTC)",
                "stream_id": "Stream ID",
                "temperature": st.column_config.NumberColumn("Température (°C)", format="%.2f"),
                "pressure": st.column_config.NumberColumn("Pression (bar)", format="%.2f"),
                "vibration": st.column_config.NumberColumn("Vibration (mm/s)", format="%.2f"),
                "status": "Statut",
            })
    col_csv.download_button(
        "Télécharger le CSV", export.to_csv(index=False).encode("utf-8"),
        file_name=f"historique_{machine}_{day}.csv", mime="text/csv",
        icon=":material/download:", on_click="ignore", width="stretch",
    )


# =====================================================================
# 10. ONGLET « ALERTES »
# =====================================================================

def condition_text(sensor: str, value, threshold) -> str:
    """Texte « valeur > seuil » ou « valeur < seuil » selon le sens du dépassement."""
    v, t = to_float(value), to_float(threshold)
    sign = "&lt;" if (v is not None and t is not None and v < t) else "&gt;"
    unit = SENSORS.get(sensor, {}).get("unit", "")
    return f"{fr_num(v)} {sign} {fr_num(t, 1)} {unit}"


@st.fragment(run_every=LIVE_REFRESH)
def alerts_view() -> None:
    recent, error = api_get("/alerts", {"limit": 10})
    if error:
        show_error(error)
        return
    machines_data, _ = api_get("/machines")
    states = {m["machine_id"]: m for m in (machines_data or {}).get("machines", [])}
    active = (recent or {}).get("active_machines", [])

    # --- A. Alertes actives (état courant Redis) ---
    section("Alertes actives",
            "Machines actuellement dans l'ensemble Redis machines:alert",
            chip(f"{len(active)} en cours", "red" if active else "green", dot=True, live=bool(active)))

    if not active:
        st.html(f'<div class="iot iot-banner c-green">{icon("check", 18)}'
                f'Aucune machine en alerte actuellement.</div>')
    else:
        cards = []
        for machine_id in active:
            state = states.get(machine_id, {})
            lines = "".join(
                f'<div class="iot-kv"><span>{SENSORS[s]["label"]}</span>'
                f'<span class="iot-out">{fr_num(state.get(s))} {SENSORS[s]["unit"]}</span></div>'
                for s in SENSORS if is_out(s, state.get(s))
            ) or '<div class="iot-note">Valeurs courantes revenues dans la plage.</div>'
            cards.append(
                f'<div class="iot-card iot-sensor is-out"><div class="iot-row">'
                f'<span class="iot-m-id">{esc(machine_id)}</span>{badge("Active", "red")}</div>'
                f'<div style="margin-top:8px">{lines}</div>'
                f'<div class="iot-note">Mesure de {iso_time(state.get("measured_at"))} UTC</div></div>'
            )
        st.html(f'<div class="iot iot-grid iot-sensors">{"".join(cards)}</div>')

    # --- B. Flux récent (Redis Stream stream:alerts) ---
    section("Flux récent", "10 dernières alertes publiées dans le Redis Stream stream:alerts",
            chip("Temps réel · Redis", "blue"))
    recent_alerts = (recent or {}).get("alerts", [])
    if recent_alerts:
        rows = "".join(
            f'<div class="iot-list-row">'
            f'<span class="iot-dot" style="color:var(--red)"></span>'
            f'<b>{esc(a.get("machine_id", "—"))}</b>'
            f'<span>{SENSORS.get(a.get("sensor_type"), {}).get("label", esc(a.get("sensor_type", "")))}</span>'
            f'<span class="iot-num">{condition_text(a.get("sensor_type"), a.get("value"), a.get("threshold"))}</span>'
            f'<span class="iot-muted iot-num">{iso_date(a.get("alert_time"))} · {iso_time(a.get("alert_time"))} UTC</span>'
            f'</div>'
            for a in recent_alerts
        )
        st.html(f'<div class="iot iot-card" style="padding:6px 18px">{rows}</div>')
    else:
        st.info("Aucune alerte dans le flux Redis.", icon=":material/info:")

    # --- C. Historique des alertes (Cassandra) ---
    section("Historique des alertes", f"Alertes archivées dans Cassandra le {day:%d/%m/%Y}",
            chip("Archivé · Cassandra", "gray"))
    history, h_error = api_get("/alerts", {"day": str(day)})
    if h_error:
        show_error(h_error)
        return
    alerts = (history or {}).get("alerts", [])
    if not alerts:
        st.info("Aucune alerte enregistrée pour cette date.", icon=":material/info:")
        return

    df = pd.DataFrame(alerts)
    col_m, col_s = st.columns([2, 1], vertical_alignment="bottom")
    selected_machines = col_m.multiselect(
        "Machines", sorted(df["machine_id"].unique()), placeholder="Toutes les machines",
        key="alert_machines")
    selected_sensors = col_s.segmented_control(
        "Capteurs", options=list(SENSORS), selection_mode="multi",
        format_func=lambda s: SENSORS[s]["label"], key="alert_sensors")

    if selected_machines:
        df = df[df["machine_id"].isin(selected_machines)]
    if selected_sensors:
        df = df[df["sensor_type"].isin(selected_sensors)]
    if df.empty:
        st.info("Aucune alerte ne correspond aux filtres.", icon=":material/filter_alt_off:")
        return

    counts = "".join(
        chip(f'{SENSORS[s]["label"]} : {fr_int((df["sensor_type"] == s).sum())}', "gray")
        for s in SENSORS
    )
    st.html(f'<div class="iot iot-chips" style="justify-content:flex-start">'
            f'{chip(f"{fr_int(len(df))} alertes", "red")}{counts}</div>')

    # Répartition réelle des alertes par machine
    by_machine = df.groupby("machine_id").size().reset_index(name="alertes")
    bars = alt.Chart(by_machine).mark_bar(color=PAL["red"], cornerRadiusTopLeft=4,
                                          cornerRadiusTopRight=4, size=18).encode(
        x=alt.X("machine_id:N", title=None, sort=MACHINE_IDS,
                axis=alt.Axis(labelAngle=0, labelColor=PAL["text2"], domainColor=PAL["grid"], ticks=False)),
        y=alt.Y("alertes:Q", title="Alertes", axis=alt.Axis(gridColor=PAL["grid"], labelColor=PAL["text2"],
                                                           titleColor=PAL["text2"], domain=False, ticks=False)),
        tooltip=[alt.Tooltip("machine_id:N", title="Machine"), alt.Tooltip("alertes:Q", title="Alertes")],
    ).properties(height=180, background="transparent").configure_view(strokeWidth=0)

    df = df.copy()
    df["heure"] = df["alert_time"].map(lambda t: f"{iso_date(t)} {iso_time(t)}")
    df["capteur"] = df["sensor_type"].map(lambda s: SENSORS.get(s, {}).get("label", s))
    df["unite"] = df["sensor_type"].map(lambda s: SENSORS.get(s, {}).get("unit", ""))
    table = df[["heure", "machine_id", "capteur", "value", "threshold", "unite", "stream_id"]]

    with st.container(key="card-alert-history"):
        st.altair_chart(bars, width="stretch")
        st.dataframe(table, hide_index=True, height=320, column_config={
            "heure": "Date et heure (UTC)", "machine_id": "Machine", "capteur": "Capteur",
            "value": st.column_config.NumberColumn("Valeur mesurée", format="%.2f"),
            "threshold": st.column_config.NumberColumn("Seuil dépassé", format="%.2f"),
            "unite": "Unité", "stream_id": "Stream ID",
        })
        st.download_button(
            "Télécharger les alertes (CSV)", table.to_csv(index=False).encode("utf-8"),
            file_name=f"alertes_{day}.csv", mime="text/csv",
            icon=":material/download:", on_click="ignore",
        )


# =====================================================================
# 11. MISE EN PAGE
# =====================================================================

header_and_kpis()

# Les onglets sont créés hors des fragments : l'onglet ouvert est conservé
tab_fleet, tab_machine, tab_history, tab_alerts = st.tabs([
    ":material/grid_view: Parc machines",
    ":material/monitoring: Détail machine",
    ":material/show_chart: Historique",
    ":material/notifications: Alertes",
], key="main_tabs")

with tab_fleet:
    fleet_view()
with tab_machine:
    machine_detail_view()
with tab_history:
    history_view()
with tab_alerts:
    alerts_view()


@st.fragment(run_every="2s")
def follow_native_theme() -> None:
    """Recharge la page lorsque le thème est changé dans le menu de Streamlit."""
    if current_palette() is not PAL:
        st.rerun()


follow_native_theme()
