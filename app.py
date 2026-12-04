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


items = cargar_items()

if "editando" not in st.session_state:
    st.session_state["editando"] = None  # índice del elemento en edición

# ---------- Estilo iOS ----------
# Colores, tipografía y radios vienen de .streamlit/config.toml. Aquí solo va
# lo que el tema no cubre: la lista agrupada con separadores finos, los
# círculos para marcar y el título grande, en modo claro y oscuro.
st.html(
    """
<style>
:root {
    --ios-card: #ffffff;
    --ios-sep: rgba(60, 60, 67, .18);
    --ios-gris: #8e8e93;
    --ios-azul: #007aff;
    --ios-rojo: #ff3b30;
    --ios-relleno: rgba(118, 118, 128, .12);
}
@media (prefers-color-scheme: dark) {
    :root {
        --ios-card: #1c1c1e;
        --ios-sep: rgba(84, 84, 88, .6);
        --ios-gris: #8d8d93;
        --ios-azul: #0a84ff;
        --ios-rojo: #ff453a;
        --ios-relleno: rgba(118, 118, 128, .24);
    }
}

#MainMenu, footer, header[data-testid="stHeader"] { display: none !important; }
.block-container { max-width: 640px; }
[data-testid="stMainBlockContainer"] {
    padding-top: calc(env(safe-area-inset-top, 0px) + 1.5rem) !important;
}
.stApp { -webkit-font-smoothing: antialiased; }

/* Título grande, como en las apps de Apple */
.st-key-cabecera h1 {
    font-size: 2.125rem;
    font-weight: 700;
    letter-spacing: -.025em;
    padding: 0 0 .55rem;
    margin: 0;
    line-height: 1.15;
}
.st-key-cabecera [data-testid="stElementContainer"],
.st-key-cabecera [data-testid="stHeading"] { margin: 0 !important; }
.st-key-cabecera [data-testid="stCaptionContainer"] p {
    color: var(--ios-gris);
    font-size: .95rem;
}

/* Campo para añadir: una cápsula con el botón dentro */
.st-key-anadir {
    background: var(--ios-card);
    border-radius: 14px;
    padding: .3rem .35rem .3rem .2rem;
}
.st-key-anadir input { font-size: 17px !important; }   /* >=16px: iOS no hace zoom */
.st-key-anadir input::placeholder { color: var(--ios-gris); }

/* Lista agrupada: una sola tarjeta con separadores finos */
.st-key-lista {
    background: var(--ios-card);
    border-radius: 14px;
    padding-left: 1rem;
    overflow: hidden;
}
.st-key-lista > [data-testid="stLayoutWrapper"] {
    border-bottom: .5px solid var(--ios-sep);
}
.st-key-lista > [data-testid="stLayoutWrapper"]:last-child { border-bottom: none; }
.st-key-lista [class*="st-key-fila_"] {
    min-height: 3.1rem;
    padding: .15rem .15rem .15rem 0;
    gap: 0 !important;
}

.st-key-lista .stCheckbox label { padding: .45rem 0; align-items: center; gap: .35rem; }
.st-key-lista .stCheckbox p { font-size: 1.0625rem; line-height: 1.35; overflow-wrap: anywhere; }
/* Casilla redonda */
.st-key-lista .stCheckbox label > span + div {
    width: 1.35rem !important;
    height: 1.35rem !important;
    border-radius: 50% !important;
    border-width: 1.5px !important;
    border-color: var(--ios-gris) !important;
    flex-shrink: 0;
}
.st-key-lista .stCheckbox label:has(input:checked) > span + div {
    border-color: var(--ios-azul) !important;
}

/* Botones de icono discretos */
.st-key-lista button[kind="tertiary"] { color: var(--ios-gris); min-height: 2.5rem; min-width: 2.5rem; }
.st-key-lista button[kind="tertiary"]:hover { color: var(--ios-azul); }
.st-key-lista [class*="st-key-borrar_"] button:hover { color: var(--ios-rojo); }
.st-key-lista .stTextInput input { font-size: 17px !important; background: var(--ios-relleno) !important; }

/* Acciones */
.stButton button, .stLinkButton a, [data-testid="stPopover"] button {
    min-height: 3.1rem;
    font-weight: 600;
    font-size: 1.0625rem;
}
.st-key-acciones button { background: var(--ios-card) !important; border: none !important; }
.st-key-nueva button, .st-key-confirmar_nueva button { color: var(--ios-rojo) !important; }
.st-key-confirmar_nueva button { background: var(--ios-relleno) !important; border: none !important; }

/* Estado vacío */
.st-key-vacio { padding: 3rem 1rem 2rem; }
.st-key-vacio [data-testid="stMarkdownContainer"] p { color: var(--ios-gris); }
.st-key-vacio_icono span { font-size: 3.25rem !important; color: var(--ios-gris); }
</style>
"""
)

n = len(items)
marcados = [i for i in range(n) if st.session_state.get(f"sel_{i}")]

# ---------- Cabecera ----------
with st.container(key="cabecera", gap="xxsmall"):
    st.title("Lista de la compra", anchor=False)
    if n == 0:
        st.caption("Nada pendiente")
    elif marcados:
        st.caption(f"{len(marcados)} de {n} en el carro")
    else:
        st.caption(f"{n} artículo{'s' if n != 1 else ''}")

# ---------- Añadir elementos ----------
with st.form("form_anadir", clear_on_submit=True, border=False):
    with st.container(
        key="anadir", horizontal=True, wrap=False, vertical_alignment="center"
    ):
        nuevos = st.text_input(
            "Añadir artículos",
            placeholder="Añadir artículo",
            label_visibility="collapsed",
        )
        enviado = st.form_submit_button("", icon=":material/arrow_upward:", type="primary")
    if enviado:
        partes = [p.strip() for p in nuevos.split(",") if p.strip()]
        if partes:
            items.extend(partes)
            guardar_items(items)
            st.rerun()
        else:
            st.toast("Escribe al menos una cosa", icon=":material/edit:")

# ---------- Lista ----------
if not items:
    with st.container(key="vacio", horizontal_alignment="center", gap=None):
        with st.container(key="vacio_icono", horizontal_alignment="center"):
            st.markdown(":material/shopping_basket:", text_alignment="center")
        st.markdown("**Todo comprado**", text_alignment="center")
        st.markdown("Añade arriba lo que falte en casa.", text_alignment="center")
else:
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
                    texto = md_escape(item)
                    if i in marcados:
                        texto = f":gray[~~{texto}~~]"
                    st.checkbox(texto, key=f"sel_{i}", width="stretch", wrap=True)
                    if st.button("", icon=":material/edit:", key=f"editar_{i}", type="tertiary"):
                        st.session_state["editando"] = i
                        st.rerun()
                    if st.button("", icon=":material/delete:", key=f"borrar_{i}", type="tertiary"):
                        items.pop(i)
                        guardar_items(items)
                        st.session_state["editando"] = None
                        limpiar_widgets()
                        st.rerun()

    st.space("small")

    # ---------- Enviar por WhatsApp ----------
    texto_lista = "🛒 *Lista de la compra*\n" + "\n".join(f"• {x}" for x in items)
    st.link_button(
        "Enviar por WhatsApp",
        f"https://wa.me/?text={quote(texto_lista)}",
        icon=":material/ios_share:",
        type="primary",
        width="stretch",
    )

    # ---------- Acciones en bloque ----------
    with st.container(key="acciones", horizontal=True):
        if st.button(
            f"Quitar marcados ({len(marcados)})" if marcados else "Quitar marcados",
            icon=":material/done_all:",
            disabled=not marcados,
            width="stretch",
        ):
            guardar_items([x for i, x in enumerate(items) if i not in marcados])
            st.session_state["editando"] = None
            limpiar_widgets()
            st.rerun()

        with st.popover("Nueva lista", icon=":material/restart_alt:", width="stretch", key="nueva"):
            st.markdown("Se borrarán todos los artículos de la lista.")
            if st.button("Borrar toda la lista", key="confirmar_nueva", width="stretch"):
                guardar_items([])
                st.session_state["editando"] = None
                limpiar_widgets()
                st.rerun()
