import json
import re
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
# Formato: {"items": [{"nombre": "Tomates", "cantidad": 2, "unidad": "kg"}, ...]}
DATA_FILE = Path(__file__).with_name("lista.json")
GIST_API = "https://api.github.com/gists/{id}"

UNIDADES = ["ud.", "kg", "g", "l", "ml", "paquete", "docena", "bote", "lata", "bolsa", "botella", "caja"]
PLURALES = {"ud.": "uds.", "paquete": "paquetes", "docena": "docenas", "bote": "botes",
            "lata": "latas", "bolsa": "bolsas", "botella": "botellas", "caja": "cajas"}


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


def _a_item(it) -> dict | None:
    """Convierte cualquier formato guardado (antiguo o nuevo) en un artículo."""
    if isinstance(it, str):
        return {"nombre": it, "cantidad": 1, "unidad": "ud."} if it.strip() else None
    if not (isinstance(it, dict) and it.get("nombre")):
        return None
    cantidad = it.get("cantidad")
    if isinstance(cantidad, str):  # versión antigua: "x2"
        m = re.search(r"\d+(?:[.,]\d+)?", cantidad)
        cantidad = float(m.group().replace(",", ".")) if m else 1
    if not isinstance(cantidad, (int, float)) or cantidad <= 0:
        cantidad = 1
    unidad = it.get("unidad") if isinstance(it.get("unidad"), str) else "ud."
    return {"nombre": str(it["nombre"]), "cantidad": cantidad, "unidad": unidad}


def _normalizar(datos) -> list[dict]:
    # Admite la lista plana de nombres de las primeras versiones y el formato
    # con cantidades, para no perder nada de lo que hubiera guardado.
    if isinstance(datos, dict):
        datos = datos.get("items", [])
    if not isinstance(datos, list):
        return []
    return [x for x in map(_a_item, datos) if x]


@st.cache_data(ttl=6, show_spinner=False)
def _leer_gist(gist_id: str, token: str) -> list[dict]:
    r = _http().get(
        GIST_API.format(id=gist_id),
        headers={"Authorization": f"Bearer {token}"},
        timeout=8,
    )
    r.raise_for_status()
    contenido = r.json()["files"].get("lista.json", {}).get("content", "[]")
    return _normalizar(json.loads(contenido or "[]"))


def cargar_items() -> list[dict]:
    cfg = _gist_config()
    if cfg:
        gist_id, token = cfg
        try:
            # En caché unos segundos: así marcar una casilla o teclear no
            # dispara una petición de red en cada rerun de Streamlit. Se copia
            # para no modificar el objeto guardado en la caché.
            return [dict(x) for x in _leer_gist(gist_id, token)]
        except requests.exceptions.HTTPError as e:
            codigo = e.response.status_code if e.response is not None else "?"
            st.error(f"No se pudo cargar la lista (código {codigo}). Recarga la página en un momento.")
            st.stop()
        except Exception:
            # Si no se puede leer, paramos: mejor no mostrar (ni machacar) nada.
            st.error("No se pudo cargar la lista. Recarga la página en un momento.")
            st.stop()
    try:
        return _normalizar(json.loads(DATA_FILE.read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def guardar_items(items: list[dict]) -> None:
    contenido = json.dumps({"items": items}, ensure_ascii=False, indent=2)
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
            st.error(f"No se pudo guardar el cambio (código {codigo}). Inténtalo de nuevo.")
            st.stop()
        except Exception:
            st.error("No se pudo guardar el cambio. Inténtalo de nuevo.")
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


def texto_cantidad(it: dict) -> str:
    """'2 kg', '3 latas', '1 docena'... o '' si es simplemente una unidad."""
    c, u = it["cantidad"], it["unidad"]
    if c == 1 and u == "ud.":
        return ""
    numero = f"{c:g}".replace(".", ",")
    return f"{numero} {PLURALES.get(u, u) if c != 1 else u}"


items = cargar_items()

if "editando" not in st.session_state:
    st.session_state["editando"] = None  # índice del elemento en edición

# ---------- Estilo ----------
# Estética iOS: fondo blanco, tarjetas con borde fino, azul del sistema
# (#007AFF) como color principal y tonos suaves para los botones secundarios.
# El tema base está en .streamlit/config.toml; aquí va lo que no cubre.
CARRITO_SVG = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' "
    "stroke='black' stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'%3E"
    "%3Cpath d='M2.5 3.5h2.2l2.3 11.2a1.6 1.6 0 0 0 1.6 1.3h8.6a1.6 1.6 0 0 0 1.6-1.2l1.6-6.8H6'/%3E"
    "%3Ccircle cx='9.5' cy='19.6' r='1.4'/%3E%3Ccircle cx='17' cy='19.6' r='1.4'/%3E%3C/svg%3E"
)
st.html(
    """
<style>
:root {
    --azul: #007aff;
    --azul-suave: #e8f1ff;
    --rojo: #ff3b30;
    --rojo-suave: #ffe9e7;
    --texto: #1c1c1e;
    --gris: #8e8e93;
    --gris2: #6d6d72;
    --borde: #e5e5ea;
    --relleno: #f2f2f7;
    --sep: rgba(60, 60, 67, .12);
}

#MainMenu, footer, header[data-testid="stHeader"] { display: none !important; }
.block-container { max-width: 640px; }
[data-testid="stMainBlockContainer"] {
    padding-top: calc(env(safe-area-inset-top, 0px) + 1.2rem) !important;
}
.stApp { -webkit-font-smoothing: antialiased; }

/* ---- Cabecera: título grande + progreso ---- */
.cabecera h1 {
    color: var(--texto) !important;
    font-size: 34px !important;          /* Large Title de iOS */
    font-weight: 700 !important;
    letter-spacing: -.02em;
    line-height: 1.12;
    margin: 0 !important;
    padding: 0 !important;
}
.cabecera p { margin: .1rem 0 0; font-size: 17px; color: var(--gris2); }
.progreso { display: flex; align-items: center; gap: .9rem; margin-top: .9rem; }
.progreso .pista {
    flex: 1;
    height: 6px;
    border-radius: 999px;
    background: var(--borde);
    overflow: hidden;
}
.progreso .relleno {
    height: 100%;
    border-radius: 999px;
    background: var(--azul);
    transition: width .35s ease;
}
.progreso span { font-size: 15px; color: var(--gris2); white-space: nowrap; font-variant-numeric: tabular-nums; }

/* ---- Tarjetas con borde fino ---- */
.st-key-anadir, .st-key-lista {
    background: #fff;
    border: 1px solid var(--borde);
    border-radius: 16px;
    box-shadow: 0 1px 3px rgba(0, 0, 0, .03);
}

/* ---- Tarjeta para añadir ---- */
.st-key-anadir { padding: .55rem .7rem .7rem; gap: .45rem !important; }
.st-key-anadir .stTextInput input {
    font-size: 17px !important;            /* >=16px: iOS no hace zoom */
    background: transparent !important;
    padding-left: .2rem;
}
.st-key-anadir input::placeholder { color: var(--gris); }
.st-key-anadir [data-testid="stTextInputRootElement"] {
    background: transparent !important;
    border-color: transparent !important;
    box-shadow: none !important;
}
.st-key-anadir_cantidad [data-testid="stNumberInputContainer"],
.st-key-anadir_cantidad .stSelectbox {
    background: #fff !important;
    border: 1px solid var(--borde) !important;
    border-radius: 12px !important;
}
.st-key-anadir_cantidad .stSelectbox * {
    background-color: transparent !important;
    border-color: transparent !important;
    box-shadow: none !important;
}
.st-key-anadir_cantidad input { font-size: 17px !important; background: transparent !important; }
.st-key-anadir_cantidad .stNumberInput { flex: 1 1 0; }
.st-key-anadir_cantidad .stSelectbox { flex: 1 1 0; }
.st-key-anadir [data-testid="stBaseButton-primaryFormSubmit"] {
    width: 2.9rem; height: 2.9rem; min-height: 2.9rem;
    padding: 0 !important;
    border-radius: 50% !important;
    background: var(--azul) !important;
    border: none !important;
}
.st-key-anadir [data-testid="stBaseButton-primaryFormSubmit"] [data-testid="stIconMaterial"] { font-size: 24px; }

/* ---- Lista ---- */
.titulo-seccion {
    font-size: 13px; font-weight: 500; letter-spacing: .03em;
    text-transform: uppercase; color: var(--gris2);
    margin: .5rem 0 -.35rem .9rem;
}
.st-key-lista { padding-left: 1rem; overflow: hidden; }
.st-key-lista > [data-testid="stLayoutWrapper"] { border-bottom: .5px solid var(--sep); }
.st-key-lista > [data-testid="stLayoutWrapper"]:last-child { border-bottom: none; }
.st-key-lista [class*="st-key-fila_"] {
    min-height: 3.2rem;
    padding: .15rem .6rem .15rem 0;
    gap: .45rem !important;
}
.st-key-lista .stCheckbox label { padding: .5rem 0; align-items: center; gap: .6rem; }
.st-key-lista .stCheckbox p {
    font-size: 17px; line-height: 1.3; overflow-wrap: anywhere; color: var(--texto);
    letter-spacing: -.01em;
}
/* Círculo de completar */
.st-key-lista .stCheckbox label > span + div {
    width: 1.45rem !important;
    height: 1.45rem !important;
    border-radius: 50% !important;
    border: 1.5px solid #c7c7cc !important;
    flex-shrink: 0;
}
.st-key-lista .stCheckbox label:has(input:checked) > span + div {
    border-color: var(--azul) !important;
    background-color: var(--azul) !important;
}
/* Pastilla de cantidad */
.st-key-lista [class*="st-key-fila_"] [data-testid="stMarkdownContainer"] { margin: 0 !important; }
.st-key-lista [class*="st-key-fila_"] .stMarkdown p {
    font-size: 13px; font-weight: 600; margin: 0 !important; line-height: 1.2; white-space: nowrap;
}
/* Botones de editar / borrar: círculos suaves */
.st-key-lista button[kind="tertiary"] {
    width: 2.1rem; height: 2.1rem; min-height: 2.1rem;
    padding: 0;
    border-radius: 50%;
}
.st-key-lista button[kind="tertiary"] [data-testid="stIconMaterial"] { font-size: 19px; }
.st-key-lista [class*="st-key-editar_"] button { background: var(--azul-suave); color: var(--azul); }
.st-key-lista [class*="st-key-borrar_"] button { background: var(--rojo-suave); color: var(--rojo); }
.st-key-lista [class*="st-key-guardar_"] button { background: var(--azul); color: #fff; }
.st-key-lista [class*="st-key-cancelar_"] button { background: var(--relleno); color: var(--gris2); }
.st-key-lista button[kind="tertiary"]:active { transform: scale(.94); }
.st-key-lista .stTextInput input,
.st-key-lista .stNumberInput input,
.st-key-lista [data-testid="stNumberInputContainer"],
.st-key-lista [data-baseweb="select"] > div { font-size: 17px !important; background: var(--relleno) !important; }
.st-key-lista [class*="st-key-fila_"]:has(.stTextInput) { padding: .6rem .6rem .6rem 0; }

/* ---- Acciones ---- */
.stButton button, .stLinkButton a, [data-testid="stPopover"] button {
    min-height: 3.1rem;
    font-weight: 600;
    font-size: 17px;
    border: none !important;
    transition: transform .1s ease, filter .15s ease;
}
.stButton button:active, .stLinkButton a:active, [data-testid="stPopover"] button:active { transform: scale(.98); }
.st-key-whatsapp a {
    background: var(--azul) !important;
    color: #fff !important;
    box-shadow: 0 6px 16px rgba(0, 122, 255, .28);
}
.st-key-whatsapp a:hover { filter: brightness(1.06); }
.st-key-quitar button {
    background: #fff !important;
    border: 1px solid var(--borde) !important;
    color: var(--texto) !important;
    font-weight: 500 !important;
}
.st-key-quitar button:disabled { color: var(--gris) !important; }
.st-key-nueva button { background: var(--azul-suave) !important; color: var(--azul) !important; }
.st-key-confirmar_nueva button { background: var(--rojo) !important; color: #fff !important; }

/* ---- Estado vacío ---- */
.vacio {
    text-align: center;
    background: #fff;
    border: 1px solid var(--borde);
    border-radius: 16px;
    padding: 2.2rem 1rem;
}
.vacio .grande {
    width: 4rem; height: 4rem; margin: 0 auto;
    display: grid; place-items: center;
    border-radius: 50%;
    background: var(--azul-suave);
}
.icono-carrito {
    display: block;
    width: 2.1rem; height: 2.1rem;
    background: var(--azul);
    -webkit-mask: url("__CARRITO__") center / contain no-repeat;
    mask: url("__CARRITO__") center / contain no-repeat;
}
.vacio b { display: block; margin: .8rem 0 .2rem; font-size: 20px; font-weight: 600; color: var(--texto); }
.vacio span { color: var(--gris); }
</style>
""".replace("__CARRITO__", CARRITO_SVG)
)

n = len(items)
marcados = [i for i in range(n) if st.session_state.get(f"sel_{i}")]

# ---------- Cabecera ----------
pendientes = n - len(marcados)
if n == 0:
    resumen = "La lista está vacía"
elif pendientes == 0:
    resumen = "¡Todo en el carro!"
else:
    resumen = f"{pendientes} cosa{'s' if pendientes != 1 else ''} por comprar"
progreso = (len(marcados) / n * 100) if n else 0

st.html(
    f"""
<div class="cabecera">
  <h1>Lista de la compra</h1>
  <p>{escape(resumen)}</p>
  <div class="progreso" role="progressbar" aria-valuemin="0" aria-valuemax="{n}" aria-valuenow="{len(marcados)}">
    <div class="pista"><div class="relleno" style="width:{progreso:.0f}%"></div></div>
    <span>{len(marcados)} de {n}</span>
  </div>
</div>
"""
)

# ---------- Añadir elementos ----------
with st.form("form_anadir", clear_on_submit=True, border=False):
    with st.container(key="anadir"):
        nuevos = st.text_input(
            "Añadir artículos",
            placeholder="¿Qué falta? Leche, pan…",
            label_visibility="collapsed",
        )
        with st.container(
            key="anadir_cantidad", horizontal=True, wrap=False, vertical_alignment="center"
        ):
            cantidad = st.number_input(
                "Cantidad", min_value=0.1, value=1.0, step=1.0, format="%g",
                label_visibility="collapsed",
            )
            unidad = st.selectbox("Unidad", UNIDADES, label_visibility="collapsed")
            enviado = st.form_submit_button("", icon=":material/add:", type="primary")
    if enviado:
        partes = [p.strip() for p in nuevos.split(",") if p.strip()]
        if partes:
            items.extend(
                {"nombre": p, "cantidad": cantidad or 1, "unidad": unidad} for p in partes
            )
            guardar_items(items)
            st.rerun()
        else:
            st.toast("Escribe al menos una cosa", icon=":material/edit:")

# ---------- Lista ----------
if not items:
    st.html(
        """
<div class="vacio">
  <div class="grande"><span class="icono-carrito"></span></div>
  <b>¡Todo comprado!</b>
  <span>Añade arriba lo que falte en casa.</span>
</div>
"""
    )
else:
    st.html('<div class="titulo-seccion">Por comprar</div>')
    with st.container(key="lista", gap=None):
        for i, item in enumerate(items):
            if st.session_state["editando"] == i:
                with st.container(key=f"fila_{i}", gap="small"):
                    nuevo_nombre = st.text_input(
                        "Nombre del artículo",
                        value=item["nombre"],
                        key=f"edit_n_{i}",
                        label_visibility="collapsed",
                    )
                    with st.container(horizontal=True, wrap=False, vertical_alignment="center"):
                        nueva_cant = st.number_input(
                            "Cantidad", min_value=0.1, value=float(item["cantidad"]), step=1.0,
                            format="%g", key=f"edit_c_{i}", label_visibility="collapsed",
                        )
                        opciones = UNIDADES if item["unidad"] in UNIDADES else [item["unidad"], *UNIDADES]
                        nueva_unidad = st.selectbox(
                            "Unidad", opciones, index=opciones.index(item["unidad"]),
                            key=f"edit_u_{i}", label_visibility="collapsed",
                        )
                        if st.button("", icon=":material/check:", key=f"guardar_{i}", type="tertiary"):
                            if nuevo_nombre.strip():
                                items[i] = {
                                    "nombre": nuevo_nombre.strip(),
                                    "cantidad": nueva_cant or 1,
                                    "unidad": nueva_unidad,
                                }
                                guardar_items(items)
                            st.session_state["editando"] = None
                            limpiar_widgets(("edit_",))
                            st.rerun()
                        if st.button("", icon=":material/close:", key=f"cancelar_{i}", type="tertiary"):
                            st.session_state["editando"] = None
                            limpiar_widgets(("edit_",))
                            st.rerun()
                continue

            with st.container(
                key=f"fila_{i}",
                horizontal=True,
                wrap=False,
                vertical_alignment="center",
                gap="small",
            ):
                texto = md_escape(item["nombre"])
                if i in marcados:
                    texto = f":gray[~~{texto}~~]"
                st.checkbox(texto, key=f"sel_{i}", width="stretch", wrap=True)
                if cant := texto_cantidad(item):
                    st.markdown(f":blue-badge[{md_escape(cant)}]", width="content")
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
    lineas = []
    for x in items:
        cant = texto_cantidad(x)
        lineas.append(f"• {x['nombre']}" + (f" — {cant}" if cant else ""))
    texto_lista = "🛒 *Lista de la compra*\n" + "\n".join(lineas)
    with st.container(key="whatsapp"):
        st.link_button(
            "Enviar por WhatsApp",
            f"https://wa.me/?text={quote(texto_lista)}",
            icon=":material/send:",
            width="stretch",
        )

    # ---------- Acciones en bloque ----------
    with st.container(horizontal=True):
        if st.button(
            f"Quitar marcados ({len(marcados)})" if marcados else "Quitar marcados",
            key="quitar",
            icon=":material/check:",
            disabled=not marcados,
            width="stretch",
        ):
            guardar_items([x for i, x in enumerate(items) if i not in marcados])
            st.session_state["editando"] = None
            limpiar_widgets()
            st.rerun()

        with st.popover("Nueva lista", icon=":material/add:", width="stretch", key="nueva"):
            st.markdown("Se borrarán **todos** los artículos de la lista.")
            if st.button("Borrar toda la lista", icon=":material/delete:", key="confirmar_nueva", width="stretch"):
                guardar_items([])
                st.session_state["editando"] = None
                limpiar_widgets()
                st.rerun()
