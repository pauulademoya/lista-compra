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

if "editando" not in st.session_state:
    st.session_state["editando"] = None  # índice del elemento en edición

# ---------- Estilo ----------
# Colores, tipografía y radios vienen de .streamlit/config.toml. Aquí va lo
# que el tema no cubre: cabecera con degradado, lista agrupada, iconos en
# pastillas de color y botones de colores.
st.html(
    """
<style>
:root {
    --sep: rgba(60, 60, 67, .14);
    --gris: #8e8e93;
    --verde: #34c759;
    --verde-osc: #1e9e52;
    --azul: #007aff;
    --naranja: #ff9500;
    --rojo: #ff3b30;
    --sombra: 0 1px 2px rgba(0, 0, 0, .04), 0 6px 20px rgba(0, 0, 0, .05);
}

#MainMenu, footer, header[data-testid="stHeader"] { display: none !important; }
.block-container { max-width: 640px; }
[data-testid="stMainBlockContainer"] {
    padding-top: calc(env(safe-area-inset-top, 0px) + 1rem) !important;
}
.stApp { -webkit-font-smoothing: antialiased; }

/* Cabecera con degradado */
.cabecera {
    position: relative;
    overflow: hidden;
    border-radius: 24px;
    padding: 1.35rem 1.35rem 1.25rem;
    background: linear-gradient(135deg, #34c759 0%, #30b0c7 100%);
    color: #fff;
    box-shadow: 0 10px 30px rgba(48, 176, 120, .28);
}
.cabecera::after {
    content: "";
    position: absolute;
    right: -40px; top: -40px;
    width: 160px; height: 160px;
    border-radius: 50%;
    background: rgba(255, 255, 255, .14);
}
.cabecera .fila { display: flex; align-items: center; gap: .9rem; position: relative; z-index: 1; }
.cabecera .logo {
    font-size: 1.9rem;
    width: 3.4rem; height: 3.4rem;
    display: grid; place-items: center;
    border-radius: 16px;
    background: rgba(255, 255, 255, .25);
    backdrop-filter: blur(6px);
}
.cabecera h1 {
    color: #fff !important;
    font-size: 1.65rem !important;
    font-weight: 800 !important;
    letter-spacing: -.02em;
    line-height: 1.1;
    margin: 0 !important;
    padding: 0 !important;
}
.cabecera p { margin: .2rem 0 0; font-size: .95rem; opacity: .92; font-weight: 500; }
.cabecera .chips { display: flex; gap: .45rem; margin-top: 1rem; position: relative; z-index: 1; flex-wrap: wrap; }
.cabecera .chip {
    background: rgba(255, 255, 255, .22);
    border-radius: 999px;
    padding: .3rem .75rem;
    font-size: .85rem;
    font-weight: 600;
}

/* Campo para añadir */
.st-key-anadir {
    background: #fff;
    border-radius: 16px;
    padding: .3rem .35rem .3rem .2rem;
    box-shadow: var(--sombra);
}
.st-key-anadir input { font-size: 17px !important; }   /* >=16px: iOS no hace zoom */
.st-key-anadir input::placeholder { color: var(--gris); }
.st-key-anadir button {
    background: linear-gradient(135deg, #34c759, #30b0c7) !important;
    border: none !important;
}

/* Lista agrupada */
.titulo-seccion {
    font-size: .8rem; font-weight: 700; letter-spacing: .06em;
    text-transform: uppercase; color: var(--gris);
    margin: .4rem 0 -.3rem 1rem;
}
.st-key-lista {
    background: #fff;
    border-radius: 18px;
    padding-left: .85rem;
    overflow: hidden;
    box-shadow: var(--sombra);
}
.st-key-lista > [data-testid="stLayoutWrapper"] { border-bottom: .5px solid var(--sep); }
.st-key-lista > [data-testid="stLayoutWrapper"]:last-child { border-bottom: none; }
.st-key-lista [class*="st-key-fila_"] {
    min-height: 3.6rem;
    padding: .2rem .4rem .2rem 0;
    gap: .15rem !important;
}
.st-key-lista .stCheckbox label { padding: .45rem 0; align-items: center; gap: .3rem; }
.st-key-lista .stCheckbox p {
    display: flex; align-items: center;
    font-size: 1.0625rem; line-height: 1.35; overflow-wrap: anywhere; font-weight: 500;
}
/* La pastilla de color con el emoji */
.st-key-lista .stCheckbox p > span:first-child {
    display: inline-grid;
    place-items: center;
    width: 2.2rem; height: 2.2rem;
    padding: 0 !important;
    margin-right: .7rem;
    flex: none;
    border-radius: 11px;
    font-size: 1.15rem;
    vertical-align: middle;
    text-decoration: none;
}
/* Casilla redonda, verde al marcar */
.st-key-lista .stCheckbox label > span + div {
    width: 1.4rem !important;
    height: 1.4rem !important;
    border-radius: 50% !important;
    border-width: 2px !important;
    border-color: #c7c7cc !important;
    flex-shrink: 0;
}
.st-key-lista .stCheckbox label:has(input:checked) > span + div {
    border-color: var(--verde) !important;
    background-color: var(--verde) !important;
}

/* Botones de editar / borrar: icono de color en un círculo suave */
.st-key-lista button[kind="tertiary"] {
    width: 2.35rem; height: 2.35rem; min-height: 2.35rem;
    border-radius: 50%;
}
.st-key-lista [class*="st-key-editar_"] button { background: rgba(0, 122, 255, .1); color: var(--azul); }
.st-key-lista [class*="st-key-borrar_"] button { background: rgba(255, 59, 48, .1); color: var(--rojo); }
.st-key-lista [class*="st-key-guardar_"] button { background: rgba(52, 199, 89, .14); color: var(--verde-osc); }
.st-key-lista [class*="st-key-cancelar_"] button { background: rgba(142, 142, 147, .14); color: var(--gris); }
.st-key-lista button[kind="tertiary"]:hover { filter: brightness(.95); }
.st-key-lista .stTextInput input { font-size: 17px !important; background: #f2f2f7 !important; }

/* Acciones de colores */
.stButton button, .stLinkButton a, [data-testid="stPopover"] button {
    min-height: 3.2rem;
    font-weight: 600;
    font-size: 1.0625rem;
    border: none !important;
}
.st-key-whatsapp a {
    background: #25d366 !important;
    color: #fff !important;
    box-shadow: 0 8px 20px rgba(37, 211, 102, .3);
}
.st-key-whatsapp a:hover { background: #1ebe5a !important; }
.st-key-quitar button { background: rgba(255, 149, 0, .14) !important; color: #c46a00 !important; }
.st-key-quitar button:disabled { background: #fff !important; color: #c7c7cc !important; }
.st-key-nueva button { background: rgba(255, 59, 48, .1) !important; color: var(--rojo) !important; }
.st-key-confirmar_nueva button { background: var(--rojo) !important; color: #fff !important; }

/* Estado vacío */
.vacio {
    text-align: center;
    background: #fff;
    border-radius: 18px;
    padding: 2.2rem 1rem;
    box-shadow: var(--sombra);
}
.vacio .grande { font-size: 3rem; line-height: 1; }
.vacio b { display: block; margin: .7rem 0 .2rem; font-size: 1.1rem; color: #1c1c1e; }
.vacio span { color: var(--gris); }
</style>
"""
)

n = len(items)
marcados = [i for i in range(n) if st.session_state.get(f"sel_{i}")]

# ---------- Cabecera ----------
if n == 0:
    resumen = "La lista está vacía"
elif marcados:
    resumen = f"{len(marcados)} de {n} ya en el carro"
else:
    resumen = f"{n} cosa{'s' if n != 1 else ''} por comprar"

st.html(
    f"""
<div class="cabecera">
  <div class="fila">
    <div class="logo">🛒</div>
    <div><h1>Lista de la compra</h1><p>{escape(resumen)}</p></div>
  </div>
</div>
"""
)

# ---------- Añadir elementos ----------
with st.form("form_anadir", clear_on_submit=True, border=False):
    with st.container(
        key="anadir", horizontal=True, wrap=False, vertical_alignment="center"
    ):
        nuevos = st.text_input(
            "Añadir artículos",
            placeholder="¿Qué falta? Leche, pan…",
            label_visibility="collapsed",
        )
        enviado = st.form_submit_button("", icon=":material/add:", type="primary")
    if enviado:
        partes = [p.strip() for p in nuevos.split(",") if p.strip()]
        if partes:
            items.extend(partes)
            guardar_items(items)
            st.rerun()
        else:
            st.toast("Escribe al menos una cosa", icon="✏️")

# ---------- Lista ----------
if not items:
    st.html(
        """
<div class="vacio">
  <div class="grande">🧺</div>
  <b>¡Todo comprado!</b>
  <span>Añade arriba lo que falte en casa ✨</span>
</div>
"""
    )
else:
    st.html('<div class="titulo-seccion">Por comprar</div>')
    with st.container(key="lista", gap=None):
        for i, item in enumerate(items):
            with st.container(
                key=f"fila_{i}",
                horizontal=True,
                wrap=False,
                vertical_alignment="center",
                gap="small",
            ):
                if st.session_state["editando"] == i:
                    nuevo_texto = st.text_input(
                        "Editar artículo",
                        value=item,
                        key=f"edit_{i}",
                        label_visibility="collapsed",
                    )
                    if st.button("", icon=":material/check:", key=f"guardar_{i}", type="tertiary"):
                        if nuevo_texto.strip():
                            items[i] = nuevo_texto.strip()
                            guardar_items(items)
                        st.session_state["editando"] = None
                        limpiar_widgets(("edit_",))
                        st.rerun()
                    if st.button("", icon=":material/close:", key=f"cancelar_{i}", type="tertiary"):
                        st.session_state["editando"] = None
                        limpiar_widgets(("edit_",))
                        st.rerun()
                else:
                    emoji, color = icono_de(item)
                    texto = md_escape(item)
                    if i in marcados:
                        texto = f":gray[~~{texto}~~]"
                    st.checkbox(
                        f":{color}-background[{emoji}] {texto}",
                        key=f"sel_{i}",
                        width="stretch",
                        wrap=True,
                    )
                    if st.button("", icon=":material/edit:", key=f"editar_{i}", type="tertiary"):
                        st.session_state["editando"] = i
                        st.rerun()
                    if st.button("", icon=":material/delete:", key=f"borrar_{i}", type="tertiary"):
                        items.pop(i)
                        guardar_items(items)
                        st.session_state["editando"] = None
                        limpiar_widgets()
                        st.rerun()

    # ---------- Enviar por WhatsApp ----------
    texto_lista = "🛒 *Lista de la compra*\n" + "\n".join(
        f"{icono_de(x)[0]} {x}" for x in items
    )
    with st.container(key="whatsapp"):
        st.link_button(
            "📲  Enviar por WhatsApp",
            f"https://wa.me/?text={quote(texto_lista)}",
            width="stretch",
        )

    # ---------- Acciones en bloque ----------
    with st.container(horizontal=True):
        if st.button(
            f"✅  Quitar marcados ({len(marcados)})" if marcados else "✅  Quitar marcados",
            key="quitar",
            disabled=not marcados,
            width="stretch",
        ):
            guardar_items([x for i, x in enumerate(items) if i not in marcados])
            st.session_state["editando"] = None
            limpiar_widgets()
            st.rerun()

        with st.popover("✨  Nueva lista", width="stretch", key="nueva"):
            st.markdown("Se borrarán **todos** los artículos de la lista.")
            if st.button("🗑️  Borrar toda la lista", key="confirmar_nueva", width="stretch"):
                guardar_items([])
                st.session_state["editando"] = None
                limpiar_widgets()
                st.rerun()
