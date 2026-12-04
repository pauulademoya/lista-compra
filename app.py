import json
from html import escape
from pathlib import Path
from urllib.parse import quote

import requests
import streamlit as st

st.set_page_config(
    page_title="Lista de la compra",
    page_icon=str(Path(__file__).with_name("docs") / "icon-192.png"),
    layout="centered",
)

# ---------- Persistencia ----------
# En tu ordenador la lista se guarda en lista.json. En Streamlit Cloud los
# archivos locales se borran al reiniciarse la app, así que allí se guarda en
# un Gist de GitHub (configurado en los "secrets" de la app).
DATA_FILE = Path(__file__).with_name("lista.json")
GIST_API = "https://api.github.com/gists/{id}"


def _gist_config() -> tuple[str, str] | None:
    try:
        return st.secrets["gist"]["id"], st.secrets["gist"]["token"]
    except Exception:
        return None


@st.cache_resource(show_spinner=False)
def _http() -> requests.Session:
    # Una sesión reutilizada entre recargas: evita repetir el apretón de manos
    # TLS con GitHub en cada interacción.
    return requests.Session()


def _extraer_nombres(datos) -> list[str]:
    # Admite tanto el formato de lista plana como el formato con
    # cantidades/categorías usado brevemente en una versión anterior, para no
    # perder nada de lo que hubiera guardado mientras tanto.
    if isinstance(datos, list):
        return [str(x) for x in datos]
    if isinstance(datos, dict) and isinstance(datos.get("items"), list):
        nombres = []
        for it in datos["items"]:
            if isinstance(it, str):
                nombres.append(it)
            elif isinstance(it, dict) and it.get("nombre"):
                nombres.append(str(it["nombre"]))
        return nombres
    return []


@st.cache_data(ttl=6, show_spinner=False)
def _leer_gist(gist_id: str, token: str) -> list[str]:
    r = _http().get(
        GIST_API.format(id=gist_id),
        headers={"Authorization": f"Bearer {token}"},
        timeout=8,
    )
    r.raise_for_status()
    contenido = r.json()["files"].get("lista.json", {}).get("content", "[]")
    return _extraer_nombres(json.loads(contenido or "[]"))


def cargar_items() -> list[str]:
    cfg = _gist_config()
    if cfg:
        gist_id, token = cfg
        try:
            # En caché unos segundos: así marcar una casilla o teclear no
            # dispara una petición de red en cada rerun de Streamlit.
            return _leer_gist(gist_id, token)
        except requests.exceptions.HTTPError as e:
            codigo = e.response.status_code if e.response is not None else "?"
            st.error(f"No se pudo cargar la lista (código {codigo}). Recarga la página en un momento 🙏")
            st.stop()
        except Exception:
            # Si no se puede leer, paramos: mejor no mostrar (ni machacar) nada.
            st.error("No se pudo cargar la lista. Recarga la página en un momento 🙏")
            st.stop()
    try:
        return _extraer_nombres(json.loads(DATA_FILE.read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def guardar_items(items: list[str]) -> None:
    contenido = json.dumps(items, ensure_ascii=False, indent=2)
    cfg = _gist_config()
    if cfg:
        gist_id, token = cfg
        try:
            r = _http().patch(
                GIST_API.format(id=gist_id),
                headers={"Authorization": f"Bearer {token}"},
                json={"files": {"lista.json": {"content": contenido}}},
                timeout=8,
            )
            r.raise_for_status()
        except requests.exceptions.HTTPError as e:
            codigo = e.response.status_code if e.response is not None else "?"
            st.error(f"No se pudo guardar el cambio (código {codigo}). Inténtalo de nuevo 🙏")
            st.stop()
        except Exception:
            st.error("No se pudo guardar el cambio. Inténtalo de nuevo 🙏")
            st.stop()
        # Invalida la caché: la próxima lectura (en este u otro dispositivo)
        # debe ver ya el cambio, no la versión anterior servida en caché.
        _leer_gist.clear()
    else:
        DATA_FILE.write_text(contenido, encoding="utf-8")


def limpiar_widgets(prefijos: tuple[str, ...] = ("sel_", "edit_")) -> None:
    """Borra estados de checkboxes/inputs para que no queden marcas obsoletas."""
    for k in list(st.session_state):
        if k.startswith(prefijos):
            del st.session_state[k]


def md_escape(texto: str) -> str:
    """Escapa el texto para que se muestre tal cual dentro de Markdown."""
    especiales = set("\\`*_{}[]()#+-.!~|<>:$")
    return "".join("\\" + c if c in especiales else c for c in texto)


# ---------- Iconos automáticos para cada artículo ----------
# Se busca la primera palabra clave que aparezca en el nombre (sin tildes ni
# mayúsculas). Las más específicas van antes que las generales.
ICONOS = [
    ("cafe", "☕"), ("te ", "🍵"), ("infusion", "🍵"), ("cola", "🥤"), ("refresco", "🥤"),
    ("cerveza", "🍺"), ("vino", "🍷"), ("zumo", "🧃"), ("agua", "💧"),
    ("pasta de dientes", "🪥"), ("panal", "👶"),
    ("leche", "🥛"), ("yogur", "🥛"), ("nata", "🥛"), ("queso", "🧀"), ("mantequilla", "🧈"),
    ("huevo", "🥚"), ("pan", "🍞"), ("baguette", "🥖"), ("croissant", "🥐"), ("galleta", "🍪"),
    ("cereal", "🥣"), ("bizcocho", "🍰"), ("tarta", "🍰"), ("chocolate", "🍫"), ("helado", "🍦"),
    ("arroz", "🍚"), ("pasta", "🍝"), ("macarron", "🍝"), ("espagueti", "🍝"), ("harina", "🌾"),
    ("boniato", "🍠"), ("batata", "🍠"), ("calabaza", "🎃"), ("pimienta", "🧂"), ("especia", "🧂"),
    ("tortilla", "🫓"), ("pan rallado", "🍞"), ("galleta", "🍪"), ("magdalena", "🧁"),
    ("salsa", "🥫"), ("ketchup", "🥫"), ("mayonesa", "🥫"), ("tomate frito", "🥫"), ("lata", "🥫"),
    ("conserva", "🥫"), ("caldo", "🍲"), ("sopa", "🍲"), ("vinagre", "🫙"), ("pizza", "🍕"), ("hamburguesa", "🍔"), ("patata", "🥔"), ("tomate", "🍅"), ("lechuga", "🥬"),
    ("ensalada", "🥗"), ("espinaca", "🥬"), ("zanahoria", "🥕"), ("cebolla", "🧅"), ("ajo", "🧄"),
    ("pimiento", "🫑"), ("pepino", "🥒"), ("calabacin", "🥒"), ("brocoli", "🥦"), ("champinon", "🍄"),
    ("seta", "🍄"), ("maiz", "🌽"), ("aguacate", "🥑"), ("berenjena", "🍆"), ("guisante", "🫛"),
    ("judia", "🫛"), ("garbanzo", "🫘"), ("lenteja", "🫘"), ("alubia", "🫘"),
    ("platano", "🍌"), ("manzana", "🍎"), ("pera", "🍐"), ("naranja", "🍊"), ("mandarina", "🍊"),
    ("limon", "🍋"), ("fresa", "🍓"), ("uva", "🍇"), ("sandia", "🍉"), ("melon", "🍈"),
    ("melocoton", "🍑"), ("pina", "🍍"), ("kiwi", "🥝"), ("cereza", "🍒"), ("coco", "🥥"),
    ("pollo", "🍗"), ("pavo", "🍗"), ("ternera", "🥩"), ("carne", "🥩"), ("filete", "🥩"),
    ("cerdo", "🥓"), ("bacon", "🥓"), ("beicon", "🥓"), ("jamon", "🍖"), ("chorizo", "🌭"),
    ("salchicha", "🌭"), ("pescado", "🐟"), ("salmon", "🐟"), ("merluza", "🐟"), ("atun", "🐟"),
    ("gamba", "🦐"), ("langostino", "🦐"), ("calamar", "🦑"), ("pulpo", "🐙"),
    ("aceite", "🫒"), ("aceituna", "🫒"), ("sal", "🧂"), ("azucar", "🍬"), ("miel", "🍯"),
    ("mermelada", "🍯"), ("frutos secos", "🥜"), ("cacahuete", "🥜"), ("nuez", "🌰"),
    ("papel", "🧻"), ("servilleta", "🧻"), ("jabon", "🧼"), ("gel", "🧴"), ("champu", "🧴"),
    ("crema", "🧴"), ("detergente", "🧺"), ("suavizante", "🧺"), ("lejia", "🧽"), ("friegasuelos", "🧽"),
    ("estropajo", "🧽"), ("esponja", "🧽"), ("bolsa", "🛍️"),
    ("cepillo", "🪥"), ("pila", "🔋"), ("bombilla", "💡"), ("flor", "💐"),
    ("perro", "🐶"), ("gato", "🐱"), ("congelad", "🧊"), ("hielo", "🧊"),
]
COLORES = ["orange", "green", "blue", "violet", "red", "yellow"]


def _normalizar(texto: str) -> str:
    sin_tildes = texto.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return f" {sin_tildes} "


def icono_de(nombre: str) -> tuple[str, str]:
    """Devuelve (emoji, color) para un artículo."""
    n = _normalizar(nombre)
    # Primero las coincidencias al principio de una palabra ("pan" en
    # "pan de molde", pero no en "champiñón").
    for clave, emoji in ICONOS:
        if f" {clave}" in n:
            return emoji, COLORES[sum(map(ord, emoji)) % len(COLORES)]
    color = COLORES[sum(map(ord, nombre)) % len(COLORES)]
    return "🛒", color


items = cargar_items()

st.session_state.setdefault("editando", None)  # índice del artículo que se edita
st.session_state.setdefault("modo_edicion", False)  # botón "Editar" de arriba

# ---------- Estilo iOS ----------
# Imita los componentes nativos: barra de navegación con título grande,
# listas agrupadas con separadores finos, filas de Ajustes con su icono de
# color y chevron, y la animación de pulsación de las filas.
st.html(
    """
<style>
:root {
    --tinte: #2fa84f;          /* color de la lista, como en Recordatorios */
    --azul: #007aff;
    --rojo: #ff3b30;
    --naranja: #ff9500;
    --verde-wa: #25d366;
    --etiqueta2: rgba(60, 60, 67, .6);
    --etiqueta3: rgba(60, 60, 67, .3);
    --sep: rgba(60, 60, 67, .18);
    --pulsado: #e5e5ea;
}

#MainMenu, footer, header[data-testid="stHeader"] { display: none !important; }
.block-container { max-width: 640px; }
[data-testid="stMainBlockContainer"] {
    padding-top: calc(env(safe-area-inset-top, 0px) + .6rem) !important;
}
.stApp { -webkit-font-smoothing: antialiased; -webkit-tap-highlight-color: transparent; }

/* ---- Barra de navegación ---- */
.st-key-nav { min-height: 2.75rem; }
.st-key-nav button {
    color: var(--azul) !important;
    font-size: 17px !important;
    font-weight: 400 !important;
    padding: 0 !important;
    min-height: 2.75rem;
}
.st-key-nav button p { font-size: 17px !important; }
.st-key-nav button:active { opacity: .35; }

.titulo-grande {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 1rem;
    margin: -1.1rem 0 .1rem;
}
.titulo-grande h1 {
    color: var(--tinte) !important;
    font-size: 34px !important;
    font-weight: 700 !important;
    letter-spacing: .01em;
    line-height: 1.15;
    margin: 0 !important;
    padding: 0 !important;
}
.titulo-grande .total {
    color: var(--tinte);
    font-size: 34px;
    font-weight: 700;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
}

/* ---- Cabeceras de sección (texto pequeño en mayúsculas) ---- */
.seccion {
    font-size: 13px;
    color: var(--etiqueta2);
    text-transform: uppercase;
    letter-spacing: .02em;
    margin: .9rem 0 -.55rem 1rem;
}

/* ---- Listas agrupadas ---- */
[class*="st-key-grupo_"] {
    background: #fff;
    border-radius: 12px;
    padding-left: 1rem;
    overflow: hidden;
}
[class*="st-key-grupo_"] > div {
    border-bottom: .5px solid var(--sep);
}
[class*="st-key-grupo_"] > div:last-child { border-bottom: none; }

/* Fila de artículo */
[class*="st-key-fila_"] {
    min-height: 2.9rem;
    padding: .1rem .75rem .1rem 0;
    gap: .25rem !important;
}
[class*="st-key-grupo_"] .stCheckbox label {
    padding: .5rem 0;
    align-items: center;
    gap: .55rem;
    width: 100%;
}
[class*="st-key-grupo_"] .stCheckbox label:active { opacity: .6; }
[class*="st-key-grupo_"] .stCheckbox p {
    display: flex;
    align-items: center;
    font-size: 17px;
    line-height: 1.3;
    letter-spacing: -.01em;
    overflow-wrap: anywhere;
}
/* Icono del artículo: cuadradito redondeado con su emoji */
[class*="st-key-grupo_"] .stCheckbox p > span:first-child {
    flex: none;
    display: inline-grid;
    place-items: center;
    width: 30px; height: 30px;
    padding: 0 !important;
    margin-right: .7rem;
    border-radius: 8px;
    font-size: 17px;
    text-decoration: none;
}
/* Círculo de completar, del color de la lista */
[class*="st-key-grupo_"] .stCheckbox label > span + div {
    width: 22px !important;
    height: 22px !important;
    border-radius: 50% !important;
    border: 1.5px solid #c7c7cc !important;
    flex-shrink: 0;
    transition: all .15s ease;
}
[class*="st-key-grupo_"] .stCheckbox label:has(input:checked) > span + div {
    border-color: var(--tinte) !important;
    background-color: var(--tinte) !important;
}

/* Botones de la fila en modo edición */
[class*="st-key-fila_"] button[kind="tertiary"] {
    width: 2.1rem; height: 2.1rem; min-height: 2.1rem;
    padding: 0;
    border-radius: 50%;
}
[class*="st-key-editar_"] button { color: var(--azul) !important; }
[class*="st-key-borrar_"] button {
    background: var(--rojo) !important; color: #fff !important;
    width: 1.45rem !important; height: 1.45rem !important; min-height: 1.45rem !important;
    margin-left: .35rem;
}
[class*="st-key-borrar_"] button [data-testid="stIconMaterial"] { font-size: 17px; }
[class*="st-key-guardar_"] button { color: var(--azul) !important; font-weight: 600; }
[class*="st-key-cancelar_"] button { color: var(--etiqueta2) !important; }
[class*="st-key-fila_"] .stTextInput input { font-size: 17px !important; background: #f2f2f7 !important; }

/* Fila "Añadir artículo" al final de la lista */
.st-key-anadir { min-height: 2.9rem; padding-right: .75rem; gap: .5rem !important; }
.st-key-anadir button {
    color: var(--tinte) !important;
    padding: 0 !important;
    min-height: 2.6rem;
}
.st-key-anadir button [data-testid="stIconMaterial"] { font-size: 26px; }
.st-key-anadir input {
    font-size: 17px !important;
    padding-left: 0 !important;
    background: transparent !important;
}
.st-key-anadir input::placeholder { color: var(--etiqueta3); }
[class*="st-key-grupo_"] [data-testid="stForm"] { padding: 0; border: none; }

/* ---- Filas de acciones, como en Ajustes ---- */
.st-key-grupo_acciones .stButton button,
.st-key-grupo_acciones .stLinkButton a {
    width: 100%;
    min-height: 2.9rem;
    padding: 0 1rem 0 0 !important;
    border-radius: 0 !important;
    border: none !important;
    background: transparent !important;
    color: #000 !important;
    font-size: 17px !important;
    font-weight: 400 !important;
    justify-content: flex-start !important;
}
.st-key-grupo_acciones .stButton button:active,
.st-key-grupo_acciones .stLinkButton a:active { background: var(--pulsado) !important; }
.st-key-grupo_acciones button > div,
.st-key-grupo_acciones a > div { width: 100%; justify-content: flex-start !important; }
.st-key-grupo_acciones p { font-size: 17px !important; }
/* El cuadradito de color con el icono blanco */
.st-key-grupo_acciones [data-testid="stIconMaterial"] {
    display: inline-grid;
    place-items: center;
    width: 29px; height: 29px;
    border-radius: 7px;
    color: #fff !important;
    font-size: 18px;
    margin-right: .45rem;
}
.st-key-accion_whatsapp [data-testid="stIconMaterial"] { background: var(--verde-wa); }
.st-key-accion_quitar [data-testid="stIconMaterial"] { background: var(--naranja); }
.st-key-accion_nueva [data-testid="stIconMaterial"] { background: var(--rojo); }
.st-key-accion_nueva button { color: var(--rojo) !important; }
.st-key-accion_quitar button:disabled { color: var(--etiqueta3) !important; }
.st-key-accion_quitar button:disabled [data-testid="stIconMaterial"] { opacity: .4; }
/* Chevron › al final de la fila */
.st-key-accion_whatsapp a > div::after,
.st-key-accion_quitar button > div::after {
    content: "\\203A";
    margin-left: auto;
    color: #c4c4c6;
    font-size: 26px;
    line-height: 1;
    font-weight: 300;
}

/* ---- Estado vacío ---- */
.vacio { text-align: center; padding: 2.2rem 1rem 1.2rem; }
.vacio .icono {
    width: 64px; height: 64px; margin: 0 auto .8rem;
    display: grid; place-items: center;
    border-radius: 50%;
    background: var(--tinte);
    font-size: 30px;
}
.vacio b { display: block; font-size: 20px; font-weight: 600; color: #000; }
.vacio span { color: var(--etiqueta2); font-size: 15px; }

.pie { text-align: center; color: var(--etiqueta2); font-size: 13px; margin-top: .6rem; }

/* ---- Alerta de confirmación ---- */
div[role="dialog"] { border-radius: 14px !important; }
.st-key-alerta_borrar button { background: var(--rojo) !important; color: #fff !important; border: none !important; }
.st-key-alerta_cancelar button { background: #f2f2f7 !important; color: var(--azul) !important; border: none !important; font-weight: 600; }
</style>
"""
)

n = len(items)
en_carro = [i for i in range(n) if st.session_state.get(f"sel_{i}")]
pendientes = [i for i in range(n) if i not in en_carro]


def salir_de_edicion() -> None:
    st.session_state["editando"] = None
    limpiar_widgets(("edit_",))


@st.dialog("¿Borrar la lista?", width="small")
def confirmar_lista_nueva() -> None:
    st.markdown("Se borrarán todos los artículos de la lista. No se puede deshacer.")
    with st.container(horizontal=True):
        if st.button("Cancelar", key="alerta_cancelar", width="stretch"):
            st.rerun()
        if st.button("Borrar", key="alerta_borrar", width="stretch"):
            guardar_items([])
            st.session_state["modo_edicion"] = False
            salir_de_edicion()
            limpiar_widgets()
            st.rerun()


def fila(i: int, item: str) -> None:
    """Una fila de la lista: círculo + icono + nombre (+ botones al editar)."""
    with st.container(
        key=f"fila_{i}", horizontal=True, wrap=False, vertical_alignment="center"
    ):
        if st.session_state["editando"] == i:
            nuevo = st.text_input(
                "Editar artículo", value=item, key=f"edit_{i}", label_visibility="collapsed"
            )
            if st.button("OK", key=f"guardar_{i}", type="tertiary"):
                if nuevo.strip():
                    items[i] = nuevo.strip()
                    guardar_items(items)
                salir_de_edicion()
                st.rerun()
            if st.button("", icon=":material/close:", key=f"cancelar_{i}", type="tertiary"):
                salir_de_edicion()
                st.rerun()
            return

        emoji, color = icono_de(item)
        texto = md_escape(item)
        if i in en_carro:
            texto = f":gray[~~{texto}~~]"
        st.checkbox(
            f":{color}-background[{emoji}] {texto}",
            key=f"sel_{i}",
            width="stretch",
            wrap=True,
        )
        if st.session_state["modo_edicion"]:
            if st.button("", icon=":material/edit:", key=f"editar_{i}", type="tertiary"):
                st.session_state["editando"] = i
                st.rerun()
            if st.button("", icon=":material/remove:", key=f"borrar_{i}", type="tertiary"):
                items.pop(i)
                guardar_items(items)
                salir_de_edicion()
                limpiar_widgets()
                st.rerun()


# ---------- Barra de navegación: "Editar" / "OK" ----------
with st.container(key="nav", horizontal=True, horizontal_alignment="right"):
    if n and st.button(
        "OK" if st.session_state["modo_edicion"] else "Editar", type="tertiary"
    ):
        st.session_state["modo_edicion"] = not st.session_state["modo_edicion"]
        salir_de_edicion()
        st.rerun()

st.html(
    f"""
<div class="titulo-grande">
  <h1>Lista de la compra</h1>
  <span class="total" aria-label="{len(pendientes)} pendientes">{len(pendientes) or ""}</span>
</div>
"""
)

# ---------- Por comprar ----------
if not items:
    st.html(
        """
<div class="vacio">
  <div class="icono">🛒</div>
  <b>Todo comprado</b>
  <span>Añade lo que falte en casa.</span>
</div>
"""
    )
else:
    st.html('<div class="seccion">Por comprar</div>')

with st.container(key="grupo_pendientes", gap=None):
    for i in pendientes:
        fila(i, items[i])

    with st.form("form_anadir", clear_on_submit=True, border=False):
        with st.container(
            key="anadir", horizontal=True, wrap=False, vertical_alignment="center"
        ):
            enviado = st.form_submit_button("", icon=":material/add_circle:", type="tertiary")
            nuevos = st.text_input(
                "Añadir artículo",
                placeholder="Añadir artículo",
                label_visibility="collapsed",
            )
        if enviado:
            partes = [p.strip() for p in nuevos.split(",") if p.strip()]
            if partes:
                items.extend(partes)
                guardar_items(items)
                st.rerun()

# ---------- En el carro ----------
if en_carro:
    st.html(f'<div class="seccion">En el carro · {len(en_carro)}</div>')
    with st.container(key="grupo_carro", gap=None):
        for i in en_carro:
            fila(i, items[i])

# ---------- Acciones ----------
if items:
    texto_lista = "🛒 *Lista de la compra*\n" + "\n".join(
        f"{icono_de(items[i])[0]} {items[i]}" for i in pendientes
    )
    with st.container(key="grupo_acciones", gap=None):
        with st.container(key="accion_whatsapp"):
            st.link_button(
                "Enviar por WhatsApp",
                f"https://wa.me/?text={quote(texto_lista)}",
                icon=":material/send:",
                width="stretch",
            )
        with st.container(key="accion_quitar"):
            if st.button(
                f"Quitar lo del carro ({len(en_carro)})" if en_carro else "Quitar lo del carro",
                icon=":material/shopping_cart_checkout:",
                disabled=not en_carro,
                width="stretch",
            ):
                guardar_items([items[i] for i in pendientes])
                salir_de_edicion()
                limpiar_widgets()
                st.rerun()
        with st.container(key="accion_nueva"):
            if st.button("Empezar lista nueva", icon=":material/delete:", width="stretch"):
                confirmar_lista_nueva()

    st.html('<div class="pie">Añade varios a la vez separándolos con comas.</div>')
