import base64
import html
import io
import os
import re
import unicodedata
import uuid
import altair as alt
import pandas as pd
import streamlit as st
from datetime import date, datetime, timedelta, timezone
from PIL import Image, ImageOps
from supabase import create_client
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether,
    Image as RLImage,
)

# ---- Textos de marca: cámbialos por los oficiales ----
NOMBRE_PROGRAMA = "Programa de Becas"
ORGANIZACION = "Sitio de Deportes"
LOGO_ARCHIVO = "logo.png"  # si subes este archivo a GitHub, se usa automáticamente

st.set_page_config(
    page_title=NOMBRE_PROGRAMA, layout="wide", initial_sidebar_state="expanded"
)

BUCKET = "documentos"
ESTADOS = ["activo", "postulante", "retirado"]
SECCIONES = [
    "Inicio", "Pendientes", "Becados", "Perfil del becado", "Donaciones del mes",
    "Nuevo becado", "Patrocinadores", "Análisis", "Mi cuenta",
]
VISTAS = ["Resumen", "Donaciones", "Gastos", "Notas", "Datos"]
UMBRAL_SALDO_BAJO = 50.0  # saldo menor a este monto se considera bajo
TIPO_CAMBIO_SUGERIDO = 7.63  # quetzales por dólar; se puede cambiar al registrar cada gasto
APP_URL = st.secrets.get("APP_URL", "http://localhost:8501").rstrip("/")

TZ = timezone(timedelta(hours=-6))  # hora de Guatemala
MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def hoy_gt():
    return datetime.now(TZ).date()


ESTILO = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Source+Serif+4:wght@600;700&display=swap');
.stApp, button, input, textarea, select {font-family: 'Inter', sans-serif !important;}
h1, h2, h3 {font-family: 'Source Serif 4', Georgia, serif !important;
            color: #0F2A43; letter-spacing: -0.01em; font-weight: 700;}
.block-container {padding-top: 4rem; max-width: 1180px;}

.barra {display: flex; align-items: center; gap: 14px; padding-bottom: 16px;
        border-bottom: 1px solid #E3E8EE; margin-bottom: 26px;}
.barra-titulo {font-family: 'Source Serif 4', Georgia, serif; font-size: 1.2rem;
               font-weight: 700; color: #0F2A43; line-height: 1.15;}
.barra-sub {font-size: .7rem; letter-spacing: .16em; text-transform: uppercase;
            color: #8A97A6; margin-top: 2px;}

[data-testid="stMetric"] {background: #FFFFFF; border: 1px solid #E3E8EE;
        border-left: 4px solid #B08D57; border-radius: 10px; padding: 14px 18px;}
[data-testid="stMetricLabel"] p {font-size: .72rem; letter-spacing: .1em;
        text-transform: uppercase; color: #8A97A6;}
[data-testid="stMetricValue"] {color: #0F2A43; font-weight: 600;}

.stButton button, .stFormSubmitButton button {border-radius: 8px; font-weight: 500;
        letter-spacing: .01em; padding: .45rem 1.2rem;}
[data-testid="stForm"] {border: 1px solid #E3E8EE; border-radius: 12px; padding: 22px;}
[data-testid="stExpander"] {border: 1px solid #E3E8EE; border-radius: 10px;}

.alerta {border: 1px solid #E3E8EE; border-left: 4px solid #B08D57;
         border-radius: 10px; padding: 14px 18px; margin-bottom: 10px; background: #FFFFFF;}
.alerta.ok {border-left-color: #2F7D5B;}
.alerta-t {font-weight: 600; color: #0F2A43;}
.alerta-d {color: #5B6B7B; font-size: .92rem; margin-top: 4px;}

/* ---------- Menú lateral ---------- */
[data-testid="stSidebar"] {background: #0F2A43; border-right: none;}
[data-testid="stSidebar"] * {color: #E6ECF2;}
.side-logo {display: inline-block; background: #FFFFFF; border-radius: 12px;
            padding: 7px; line-height: 0;}
.side-titulo {font-family: 'Source Serif 4', Georgia, serif; font-size: 1.2rem;
              font-weight: 700; color: #FFFFFF !important; margin-top: 14px; line-height: 1.2;}
.side-sub {font-size: .66rem; letter-spacing: .18em; text-transform: uppercase;
           color: #D9BF8F !important; margin: 3px 0 26px;}
.side-et {font-size: .66rem; letter-spacing: .16em; text-transform: uppercase;
          color: #8FA3B8 !important; margin-bottom: 6px;}
[data-testid="stSidebar"] [role="radiogroup"] {gap: 2px;}
[data-testid="stSidebar"] [role="radiogroup"] label {
        padding: 10px 14px; border-radius: 8px; width: 100%;
        border-left: 3px solid transparent;}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {display: none;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {background: rgba(255,255,255,.08);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
        background: rgba(255,255,255,.13); border-left: 3px solid #B08D57;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {
        color: #FFFFFF !important; font-weight: 600;}
[data-testid="stSidebar"] hr {border-color: rgba(255,255,255,.15);}
[data-testid="stSidebar"] .stButton button {
        background: transparent; border: 1px solid rgba(255,255,255,.35); color: #FFFFFF;}
[data-testid="stSidebar"] .stButton button:hover {
        background: rgba(255,255,255,.1); border-color: #FFFFFF;}

/* ---------- Encabezado de perfil y página del patrocinador ---------- */
.hero {display: flex; flex-wrap: wrap; gap: 28px; align-items: center;
       background: #0F2A43; border-radius: 14px; padding: 30px 34px;
       border-bottom: 4px solid #B08D57; margin: 6px 0 18px;}
.hero-etiqueta {font-size: .7rem; letter-spacing: .18em; text-transform: uppercase;
                color: #D9BF8F; margin-bottom: 6px;}
.hero-nombre {font-family: 'Source Serif 4', Georgia, serif; font-size: 2rem;
              font-weight: 700; color: #FFFFFF; line-height: 1.15;}
.hero-sub {font-size: 1rem; color: #C9D4DF; margin-top: 6px;}
.foto-nino {width: 140px; height: 140px; border-radius: 14px; object-fit: cover;
            border: 3px solid #FFFFFF; box-shadow: 0 6px 18px rgba(0,0,0,.28);}
.foto-vacia {display: flex; align-items: center; justify-content: center;
             background: rgba(255,255,255,.1); color: #D9BF8F; font-size: .75rem;
             letter-spacing: .12em; text-transform: uppercase; text-align: center;}
.ficha {display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
        gap: 12px; margin: 4px 0 26px;}
.dato {background: #FFFFFF; border: 1px solid #E3E8EE; border-radius: 10px;
       padding: 14px 16px;}
.dato-et {font-size: .68rem; letter-spacing: .12em; text-transform: uppercase;
          color: #8A97A6; margin-bottom: 5px;}
.dato-val {font-size: 1.02rem; font-weight: 600; color: #0F2A43;}

.acceso {max-width: 420px; margin: 4vh auto 0;}
.pie {color: #8A97A6; font-size: .78rem; text-align: center; margin-top: 2.5rem;
      padding-top: 14px; border-top: 1px solid #E3E8EE;}
</style>
"""

ESTILO_PATROCINADOR = """
<style>
header, footer, #MainMenu, [data-testid="stToolbar"],
[data-testid="stDecoration"] {visibility: hidden; height: 0;}
.block-container {padding-top: 2rem;}
</style>
"""

st.markdown(ESTILO, unsafe_allow_html=True)

if "sb" not in st.session_state:
    st.session_state.sb = create_client(
        st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"]
    )
sb = st.session_state.sb


# ---------------- MARCA ----------------
def logo_html(alto=46):
    """Usa logo.png si existe; si no, una marca provisional."""
    if os.path.exists(LOGO_ARCHIVO):
        with open(LOGO_ARCHIVO, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return f'<img src="data:image/png;base64,{b64}" style="height:{alto}px;width:auto;">'
    return (
        f'<svg width="{alto}" height="{alto}" viewBox="0 0 48 48" xmlns="http://www.w3.org/2000/svg">'
        '<rect width="48" height="48" rx="10" fill="#0F2A43"/>'
        '<path d="M10 33 C18 33 22 22 38 14" stroke="#B08D57" stroke-width="3.5" '
        'fill="none" stroke-linecap="round"/>'
        '<circle cx="38" cy="14" r="3.5" fill="#B08D57"/>'
        '<path d="M10 39 H38" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round"/>'
        '</svg>'
    )


def barra_marca():
    st.markdown(
        f'<div class="barra">{logo_html()}<div>'
        f'<div class="barra-titulo">{html.escape(NOMBRE_PROGRAMA)}</div>'
        f'<div class="barra-sub">{html.escape(ORGANIZACION)}</div></div></div>',
        unsafe_allow_html=True,
    )


# ---------------- UTILIDADES ----------------
def subir_archivo(archivo, becado_id, carpeta):
    ext = os.path.splitext(archivo.name)[1].lower() or ".bin"
    ruta = f"{becado_id}/{carpeta}/{uuid.uuid4().hex}{ext}"
    sb.storage.from_(BUCKET).upload(
        ruta, archivo.getvalue(), file_options={"content-type": archivo.type}
    )
    return ruta


def subir_foto_perfil(archivo, becado_id):
    try:
        img = ImageOps.exif_transpose(Image.open(archivo)).convert("RGB")
        img.thumbnail((800, 800))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        datos = buf.getvalue()
    except Exception:
        raise ValueError("No se pudo leer la foto. Prueba con otra imagen (JPG o PNG).")
    ruta = f"{becado_id}/perfil/{uuid.uuid4().hex}.jpg"
    sb.storage.from_(BUCKET).upload(ruta, datos, file_options={"content-type": "image/jpeg"})
    return ruta


def url_firmada(ruta, cliente=None, segundos=3600):
    cliente = cliente or sb
    r = cliente.storage.from_(BUCKET).create_signed_url(ruta, segundos)
    return r.get("signedURL") or r.get("signedUrl")


def mostrar_archivo(ruta, cliente=None):
    url = url_firmada(ruta, cliente)
    if not url:
        st.warning("No se pudo cargar el archivo.")
    elif ruta.lower().endswith(".pdf"):
        st.link_button("Abrir PDF", url)
    else:
        st.image(url, width=420)


def dinero(nombre):
    return st.column_config.NumberColumn(nombre, format="$%.2f")


def usd(v):
    return f"${float(v or 0):,.2f}"


CFG_BECADOS = {
    "nombre": "Nombre", "edad": "Edad", "carrera": "Carrera",
    "establecimiento": "Establecimiento", "estado": "Estado",
    "fecha_ingreso": "Ingreso", "patrocinador": "Patrocinador",
    "monto_mensual": dinero("Aporte mensual"), "saldo": dinero("Saldo actual"),
}
CFG_DON = {
    "mes": "Mes", "monto": dinero("Monto"),
    "llego": st.column_config.CheckboxColumn("Recibida"),
    "fecha_recibida": "Fecha de recepción",
}
CFG_GAS = {
    "fecha": "Fecha", "monto": dinero("Monto ($)"),
    "monto_gtq": st.column_config.NumberColumn("Pagado en quetzales", format="Q%.2f"),
    "tipo_cambio": st.column_config.NumberColumn("Tipo de cambio", format="%.4f"),
    "concepto": "Concepto", "detalle": "Detalle",
}
COLS_GASTO = ("fecha", "monto", "monto_gtq", "tipo_cambio", "concepto", "detalle")


def dato(etiqueta, valor):
    return (
        f'<div class="dato"><div class="dato-et">{html.escape(etiqueta)}</div>'
        f'<div class="dato-val">{html.escape(str(valor))}</div></div>'
    )


# ---------------- PÁGINA DEL PATROCINADOR (solo lectura, sin dinero, en inglés) ----------------
def vista_patrocinador(token):
    # Nombres de marca para el patrocinador: cámbialos por los oficiales en inglés
    PROGRAMA_EN = "Scholarship Program"
    ORGANIZACION_EN = ORGANIZACION
    MESES_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    ESTADOS_EN = {"activo": "Active", "postulante": "Applicant", "retirado": "Withdrawn"}

    st.markdown(ESTILO_PATROCINADOR, unsafe_allow_html=True)
    st.markdown(
        """<style>
        .pat-saludo {margin: 0 0 24px;}
        .pat-saludo-et {font-size: .7rem; letter-spacing: .18em; text-transform: uppercase;
                        color: #B08D57; font-weight: 600;}
        .pat-saludo-t {font-family: 'Source Serif 4', Georgia, serif; font-size: 1.75rem;
                       font-weight: 700; color: #0F2A43; line-height: 1.2; margin-top: 4px;}
        .pat-saludo-d {color: #5B6B7B; margin-top: 8px; max-width: 640px; line-height: 1.5;}
        .pat-sec {font-family: 'Source Serif 4', Georgia, serif; font-size: 1.25rem;
                  font-weight: 700; color: #0F2A43; margin: 8px 0 2px;}
        .pat-sec-d {color: #8A97A6; font-size: .85rem; margin-bottom: 12px;}
        .chip {display: inline-block; padding: 3px 12px; border-radius: 999px;
               font-size: .7rem; letter-spacing: .12em; text-transform: uppercase;
               font-weight: 600; margin-top: 14px; color: #D9BF8F;
               border: 1px solid rgba(217,191,143,.55); background: rgba(217,191,143,.12);}
        </style>""",
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="barra">{logo_html()}<div>'
        f'<div class="barra-titulo">{html.escape(PROGRAMA_EN)}</div>'
        f'<div class="barra-sub">{html.escape(ORGANIZACION_EN)}</div></div></div>',
        unsafe_allow_html=True,
    )

    def fecha_en(v):
        try:
            d = date.fromisoformat(str(v)[:10])
            return f"{MESES_EN[d.month - 1]} {d.day}, {d.year}"
        except Exception:
            return "-"

    def archivo_en(ruta, cliente):
        url = url_firmada(ruta, cliente)
        if not url:
            st.warning("The file could not be loaded.")
        elif ruta.lower().endswith(".pdf"):
            st.link_button("Open PDF", url)
        else:
            st.image(url, width=420)

    def tiempo_programa(f):
        try:
            d = date.fromisoformat(str(f)[:10])
        except Exception:
            return "-"
        h = hoy_gt()
        meses = max((h.year - d.year) * 12 + h.month - d.month, 0)
        if meses < 1:
            return "Just enrolled"
        anios, resto = divmod(meses, 12)
        partes = []
        if anios:
            partes.append(f"{anios} year" + ("s" if anios > 1 else ""))
        if resto:
            partes.append(f"{resto} month" + ("s" if resto > 1 else ""))
        return " and ".join(partes)

    try:
        uuid.UUID(token)
    except ValueError:
        st.error("This link is not valid.")
        return

    adm = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_SECRET_KEY"])
    pat = (
        adm.table("patrocinadores").select("id, nombre")
        .eq("token_acceso", token).execute().data
    )
    if not pat:
        st.error("This link is not valid or is no longer active.")
        return
    pat = pat[0]

    ninos = (
        adm.table("becados")
        .select("id, nombre, edad, carrera, establecimiento, estado, fecha_ingreso, foto_url")
        .eq("patrocinador_id", pat["id"]).order("nombre").execute().data
    )

    st.markdown(
        '<div class="pat-saludo">'
        '<div class="pat-saludo-et">Progress report</div>'
        f'<div class="pat-saludo-t">Dear {html.escape(pat["nombre"])},</div>'
        '<div class="pat-saludo-d">Thank you for your support. Here you can see how '
        'your scholarship student is progressing in their studies.</div></div>',
        unsafe_allow_html=True,
    )

    if not ninos:
        st.info("No students have been assigned to your account yet.")
        return

    # Selector de becado (solo si apoya a más de uno)
    if len(ninos) > 1:
        st.markdown(
            '<div class="pat-sec">Your students</div>'
            '<div class="pat-sec-d">Select the student you would like to view.</div>',
            unsafe_allow_html=True,
        )
        ids_n = [x["id"] for x in ninos]
        nombres_n = {x["id"]: x["nombre"] for x in ninos}
        sel_id = st.segmented_control(
            "Student", ids_n, format_func=lambda i: nombres_n[i],
            key=f"pat_sel_{token[:8]}", default=ids_n[0], label_visibility="collapsed",
        )
        n = next((x for x in ninos if x["id"] == sel_id), ninos[0])
    else:
        n = ninos[0]

    foto = url_firmada(n["foto_url"], adm) if n.get("foto_url") else None
    if foto:
        img = f'<img class="foto-nino" src="{html.escape(foto)}">'
    else:
        img = '<div class="foto-nino foto-vacia">No photo</div>'
    carrera = html.escape(n["carrera"] or "Program of study to be defined")
    estado_en = ESTADOS_EN.get(n.get("estado"), "-")
    st.markdown(
        f'<div class="hero">{img}<div>'
        '<div class="hero-etiqueta">Scholarship student</div>'
        f'<div class="hero-nombre">{html.escape(n["nombre"])}</div>'
        f'<div class="hero-sub">{carrera}</div>'
        f'<span class="chip">{html.escape(estado_en)}</span>'
        '</div></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="ficha">'
        + dato("Age", f"{n['edad']} years old" if n.get("edad") else "-")
        + dato("Enrollment date", fecha_en(n.get("fecha_ingreso")))
        + dato("Time in the program", tiempo_programa(n.get("fecha_ingreso")))
        + dato("School", n.get("establecimiento") or "-")
        + "</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="pat-sec">Academic progress</div>'
        '<div class="pat-sec-d">Grades by period.</div>',
        unsafe_allow_html=True,
    )
    notas = (
        adm.table("notas").select("periodo, comentario, foto_url, creado_en")
        .eq("becado_id", n["id"]).order("creado_en", desc=True).execute().data
    )
    if not notas:
        st.info("No grades have been recorded yet.")
    for i, nota in enumerate(notas):
        with st.expander(nota["periodo"], expanded=(i == 0)):
            if nota["comentario"]:
                st.write(nota["comentario"])
            if nota["foto_url"]:
                archivo_en(nota["foto_url"], adm)

    st.markdown(
        f'<div class="pie">{html.escape(PROGRAMA_EN)} · {html.escape(ORGANIZACION_EN)}<br>'
        'Confidential information, for the exclusive use of the sponsor.</div>',
        unsafe_allow_html=True,
    )


token = st.query_params.get("t")
if token:
    vista_patrocinador(token)
    st.stop()


# ---------------- ACCESO DEL EQUIPO ----------------
def pantalla_login():
    _, centro, _ = st.columns([1, 1.2, 1])
    with centro:
        st.markdown('<div class="acceso">', unsafe_allow_html=True)
        barra_marca()
        st.markdown("### Acceso al sistema")
        st.caption("Ingrese con su correo y contraseña institucional.")
        with st.form("login"):
            correo = st.text_input("Correo electrónico")
            clave = st.text_input("Contraseña", type="password")
            entrar = st.form_submit_button("Ingresar", type="primary", use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)
    if entrar:
        try:
            res = sb.auth.sign_in_with_password({"email": correo, "password": clave})
            st.session_state.user = res.user
            st.rerun()
        except Exception:
            with centro:
                st.error("Correo o contraseña incorrectos.")


if "user" not in st.session_state:
    pantalla_login()
    st.stop()


# ---------------- NAVEGACIÓN ----------------
def ir_a(seccion_destino, becado_id=None, vista=None):
    """Cambia de sección (y de becado y pestaña del perfil) desde un botón."""
    st.session_state["seccion"] = seccion_destino
    if becado_id is not None:
        st.session_state["perfil_becado"] = becado_id
    if vista:
        st.session_state["perfil_vista"] = vista


def aviso_y_recargar(mensaje):
    st.session_state["_aviso"] = mensaje
    st.rerun()


# ---------------- DATOS COMUNES ----------------
hoy = hoy_gt()
becados = sb.table("becados").select("*").order("nombre").execute().data
patrocinadores = sb.table("patrocinadores").select("*").order("nombre").execute().data
saldos = {
    s["id"]: float(s["saldo"] or 0)
    for s in sb.table("saldo_becados").select("id, saldo").execute().data
}
nombres = {b["id"]: b["nombre"] for b in becados}
pat_nombres = {p["id"]: p["nombre"] for p in patrocinadores}
activos = [b for b in becados if b["estado"] == "activo"]

# ---------------- PENDIENTES (se calculan en cada pantalla) ----------------
mes_actual = hoy.replace(day=1).isoformat()
don_mes = (
    sb.table("donaciones").select("becado_id, monto, llego")
    .eq("mes", mes_actual).execute().data
)
recibidas_ids = {d["becado_id"] for d in don_mes if d["llego"]}
monto_recibido = sum(float(d["monto"] or 0) for d in don_mes if d["llego"])
con_notas = {r["becado_id"] for r in sb.table("notas").select("becado_id").execute().data}
sin_recibo = {}
for g in sb.table("gastos").select("becado_id, recibo_url").execute().data:
    if not g["recibo_url"]:
        sin_recibo[g["becado_id"]] = sin_recibo.get(g["becado_id"], 0) + 1

TIPOS = [
    "Saldo bajo", "Donación pendiente", "Sin patrocinador",
    "Sin notas", "Sin fotografía", "Gasto sin comprobante",
]

atencion = []  # lista de (becado, [(tipo, texto, vista_destino), ...])
for b in activos:
    temas = []
    if saldos.get(b["id"], 0.0) < UMBRAL_SALDO_BAJO:
        temas.append(("Saldo bajo", f"Saldo bajo ({usd(saldos.get(b['id'], 0.0))})", "Resumen"))
    if b["id"] not in recibidas_ids and (
        not b.get("fecha_ingreso") or b["fecha_ingreso"] <= hoy.isoformat()
    ):
        temas.append(("Donación pendiente", f"Donación de {MESES[hoy.month - 1]} pendiente", "Donaciones"))
    if not b.get("patrocinador_id"):
        temas.append(("Sin patrocinador", "Sin patrocinador", "Datos"))
    if b["id"] not in con_notas:
        temas.append(("Sin notas", "Sin notas registradas", "Notas"))
    if not b.get("foto_url"):
        temas.append(("Sin fotografía", "Sin fotografía", "Datos"))
    if sin_recibo.get(b["id"]):
        temas.append(
            ("Gasto sin comprobante", f"{sin_recibo[b['id']]} gasto(s) sin comprobante", "Gastos")
        )
    if temas:
        atencion.append((b, temas))
atencion.sort(key=lambda x: -len(x[1]))
total_pend = sum(len(t) for _, t in atencion)


# ---------------- MENÚ LATERAL ----------------
def etiqueta_menu(nombre):
    if nombre == "Pendientes" and total_pend:
        return f"Pendientes ({total_pend})"
    return nombre


with st.sidebar:
    st.markdown(f'<div class="side-logo">{logo_html(40)}</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="side-titulo">{html.escape(NOMBRE_PROGRAMA)}</div>'
        f'<div class="side-sub">{html.escape(ORGANIZACION)}</div>'
        '<div class="side-et">Menú</div>',
        unsafe_allow_html=True,
    )
    seccion = st.radio(
        "Menú", SECCIONES, key="seccion", label_visibility="collapsed",
        format_func=etiqueta_menu,
    )
    st.divider()
    st.caption(st.session_state.user.email)
    if st.button("Cerrar sesión"):
        sb.auth.sign_out()
        del st.session_state["user"]
        st.session_state.pop("toast_inicio", None)
        st.rerun()

if "_aviso" in st.session_state:
    st.success(st.session_state.pop("_aviso"))

# Aviso al entrar (una sola vez por sesión)
if "toast_inicio" not in st.session_state:
    st.session_state["toast_inicio"] = True
    if atencion:
        st.toast(f"Tiene {total_pend} pendientes en {len(atencion)} becado(s). Vea la sección Pendientes.")


# ---------------- REPORTES PDF (se usan desde el perfil) ----------------
MESES_PDF = [m.capitalize() for m in MESES]
C_NAVY = colors.HexColor("#0F2A43")
C_DORADO = colors.HexColor("#B08D57")
C_GRIS = colors.HexColor("#5B6B7B")
C_LINEA = colors.HexColor("#E3E8EE")
C_FONDO = colors.HexColor("#F5F7FA")
C_TEXTO = colors.HexColor("#1B2733")
ANCHO = 17.5 * cm

ST = {
    "et": ParagraphStyle("et", fontName="Helvetica-Bold", fontSize=8, textColor=C_DORADO, leading=10, spaceAfter=4),
    "titulo": ParagraphStyle("titulo", fontName="Times-Bold", fontSize=22, textColor=C_NAVY, leading=26),
    "sub": ParagraphStyle("sub", fontName="Helvetica", fontSize=11, textColor=C_GRIS, leading=14, spaceAfter=10),
    "h2": ParagraphStyle("h2", fontName="Times-Bold", fontSize=14, textColor=C_NAVY, leading=18, spaceBefore=14, spaceAfter=6),
    "txt": ParagraphStyle("txt", fontName="Helvetica", fontSize=9.5, textColor=C_TEXTO, leading=13),
    "peq": ParagraphStyle("peq", fontName="Helvetica", fontSize=8.5, textColor=C_TEXTO, leading=11),
    "nota_t": ParagraphStyle("nota_t", fontName="Helvetica-Bold", fontSize=10, textColor=C_NAVY, leading=13, spaceBefore=8, spaceAfter=2),
    "et_dato": ParagraphStyle("et_dato", fontName="Helvetica-Bold", fontSize=7.5, textColor=C_GRIS, leading=9),
    "val_dato": ParagraphStyle("val_dato", fontName="Helvetica-Bold", fontSize=10.5, textColor=C_NAVY, leading=13),
}


def par(texto, estilo):
    return Paragraph(html.escape(str(texto)).replace("\n", "<br/>"), estilo)


def fmt_fecha(v):
    if not v:
        return "-"
    try:
        return date.fromisoformat(str(v)[:10]).strftime("%d/%m/%Y")
    except Exception:
        return str(v)


def fmt_mes(v):
    try:
        return f"{MESES_PDF[int(str(v)[5:7]) - 1]} {str(v)[:4]}"
    except Exception:
        return str(v)


def nombre_archivo(prefijo, nombre):
    base = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    limpio = re.sub(r"[^A-Za-z0-9]+", "_", base).strip("_") or "becado"
    return f"{prefijo}_{limpio}.pdf"


def imagen_pdf(ruta, ancho_max, alto_max):
    """Descarga una imagen privada y la prepara para el PDF. Devuelve None si no se puede."""
    if not ruta or ruta.lower().endswith(".pdf"):
        return None
    try:
        datos = sb.storage.from_(BUCKET).download(ruta)
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert("RGB")
        img.thumbnail((1000, 1000))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        buf.seek(0)
        w, h = img.size
        escala = min(ancho_max / w, alto_max / h)
        return RLImage(buf, width=w * escala, height=h * escala)
    except Exception:
        return None


def pagina_pdf(pie):
    def dibujar(c, doc):
        w, h = letter
        c.saveState()
        c.setFillColor(C_NAVY)
        c.rect(0, h - 1.5 * cm, w, 1.5 * cm, fill=1, stroke=0)
        c.setFillColor(C_DORADO)
        c.rect(0, h - 1.58 * cm, w, 0.08 * cm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Times-Bold", 13)
        c.drawString(2 * cm, h - 0.95 * cm, NOMBRE_PROGRAMA)
        c.setFont("Helvetica", 8)
        c.drawRightString(w - 2 * cm, h - 0.95 * cm, ORGANIZACION.upper())
        c.setFillColor(C_GRIS)
        c.setFont("Helvetica", 8)
        c.drawString(2 * cm, 1.1 * cm, pie)
        c.drawRightString(w - 2 * cm, 1.1 * cm, f"Página {doc.page}")
        c.restoreState()
    return dibujar


def construir_pdf(story, pie):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter, leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2.6 * cm, bottomMargin=2 * cm, title=NOMBRE_PROGRAMA,
    )
    f = pagina_pdf(pie)
    doc.build(story, onFirstPage=f, onLaterPages=f)
    return buf.getvalue()


def tabla_datos(filas, ancho):
    t = Table(
        [[par(a, ST["et_dato"]), par(b, ST["txt"])] for a, b in filas],
        colWidths=[3.6 * cm, ancho - 3.6 * cm],
    )
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, C_LINEA),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def tabla_movimientos(filas, anchos, derecha=()):
    t = Table(filas, colWidths=anchos, repeatRows=1)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), C_NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("TEXTCOLOR", (0, 1), (-1, -1), C_TEXTO),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C_FONDO]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, C_LINEA),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for c in derecha:
        estilo.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(estilo))
    return t


def pdf_ficha(b, patrocinador, notas):
    story = [
        par("FICHA DEL BECADO", ST["et"]),
        par(b["nombre"], ST["titulo"]),
        par(b.get("carrera") or "Carrera por definir", ST["sub"]),
    ]
    filas = [
        ("Edad", b.get("edad") or "-"),
        ("Estado", (b.get("estado") or "-").capitalize()),
        ("Fecha de ingreso", fmt_fecha(b.get("fecha_ingreso"))),
        ("Establecimiento", b.get("establecimiento") or "-"),
        ("Patrocinador", patrocinador or "Sin asignar"),
    ]
    foto = imagen_pdf(b.get("foto_url"), 4.2 * cm, 4.2 * cm)
    if foto:
        bloque = Table([[foto, tabla_datos(filas, 12.8 * cm)]], colWidths=[4.7 * cm, 12.8 * cm])
        bloque.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 0)]))
        story.append(bloque)
    else:
        story.append(tabla_datos(filas, ANCHO))

    story.append(par("Notas y avance académico", ST["h2"]))
    if not notas:
        story.append(par("Aún no hay notas registradas.", ST["txt"]))
    for n in notas:
        bloque = [par(n["periodo"], ST["nota_t"])]
        if n.get("comentario"):
            bloque.append(par(n["comentario"], ST["txt"]))
        if n.get("foto_url"):
            img = imagen_pdf(n["foto_url"], 13 * cm, 9 * cm)
            if img:
                bloque += [Spacer(1, 4), img]
            else:
                bloque.append(par("Documento adjunto disponible en el sistema.", ST["peq"]))
        story.append(KeepTogether(bloque))

    story += [Spacer(1, 16), par(f"Emitido el {hoy_gt().strftime('%d/%m/%Y')}.", ST["peq"])]
    return construir_pdf(story, "Información confidencial, de uso exclusivo del patrocinador.")


def pdf_estado(b, patrocinador, donaciones, gastos):
    fondo = float(b.get("saldo_inicial") or 0)
    recibido = sum(float(d["monto"] or 0) for d in donaciones if d["llego"])
    gastado = sum(float(g["monto"] or 0) for g in gastos)
    saldo = fondo + recibido - gastado

    story = [
        par("ESTADO DE CUENTA", ST["et"]),
        par(b["nombre"], ST["titulo"]),
        par(f"{b.get('carrera') or 'Carrera por definir'} · Patrocinador: {patrocinador or 'Sin asignar'}", ST["sub"]),
    ]

    def caja(etiqueta, valor):
        return [par(etiqueta, ST["et_dato"]), par(valor, ST["val_dato"])]

    resumen = Table(
        [[caja("FONDO INICIAL", usd(fondo)), caja("DONACIONES RECIBIDAS", usd(recibido)),
          caja("GASTOS", usd(gastado)), caja("SALDO ACTUAL", usd(saldo))]],
        colWidths=[ANCHO / 4] * 4,
    )
    resumen.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), C_FONDO),
        ("BOX", (0, 0), (-1, -1), 0.6, C_LINEA),
        ("INNERGRID", (0, 0), (-1, -1), 0.6, C_LINEA),
        ("LINEABOVE", (3, 0), (3, 0), 2.5, C_DORADO),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(resumen)

    story.append(par("Donaciones", ST["h2"]))
    if donaciones:
        filas = [["Mes", "Monto", "Estado", "Fecha de recepción"]]
        for d in donaciones:
            filas.append([
                fmt_mes(d["mes"]), usd(d["monto"]),
                "Recibida" if d["llego"] else "Pendiente", fmt_fecha(d.get("fecha_recibida")),
            ])
        story.append(tabla_movimientos(filas, [5 * cm, 3.5 * cm, 4 * cm, 5 * cm], derecha=(1,)))
    else:
        story.append(par("Sin donaciones registradas.", ST["txt"]))

    story.append(par("Gastos", ST["h2"]))
    if gastos:
        filas = [["Fecha", "Concepto", "Detalle", "Monto", "Comprobante"]]
        for g in gastos:
            detalle_txt = g.get("detalle") or "-"
            if g.get("monto_gtq") and g.get("tipo_cambio"):
                detalle_txt += (
                    f" (Q{float(g['monto_gtq']):,.2f} a Q{float(g['tipo_cambio']):.2f} por $1)"
                )
            filas.append([
                fmt_fecha(g["fecha"]), g["concepto"], par(detalle_txt, ST["peq"]),
                usd(g["monto"]), "Sí" if g.get("recibo_url") else "No",
            ])
        story.append(tabla_movimientos(
            filas, [2.4 * cm, 3.2 * cm, 6.6 * cm, 2.6 * cm, 2.7 * cm], derecha=(3,)
        ))

        por_concepto = {}
        for g in gastos:
            por_concepto[g["concepto"]] = por_concepto.get(g["concepto"], 0.0) + float(g["monto"] or 0)
        story.append(par("Gastos por concepto", ST["h2"]))
        filas = [["Concepto", "Total"]] + [[k, usd(v)] for k, v in sorted(por_concepto.items(), key=lambda x: -x[1])]
        story.append(tabla_movimientos(filas, [10 * cm, 7.5 * cm], derecha=(1,)))
    else:
        story.append(par("Sin gastos registrados.", ST["txt"]))

    story += [Spacer(1, 16), par(f"Emitido el {hoy_gt().strftime('%d/%m/%Y')}.", ST["peq"])]
    return construir_pdf(story, "Documento de uso interno. No compartir con patrocinadores.")


# =====================================================================
# INICIO
# =====================================================================
if seccion == "Inicio":
    hora = datetime.now(TZ).hour
    saludo = "Buenos días" if hora < 12 else ("Buenas tardes" if hora < 19 else "Buenas noches")
    st.subheader(saludo)
    st.caption(f"{hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}")

    recibidas_activos = len([b for b in activos if b["id"] in recibidas_ids])

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Becados activos", len(activos))
    k2.metric(f"Donaciones de {MESES[hoy.month - 1]}", f"{recibidas_activos} de {len(activos)}")
    k3.metric("Recibido este mes", usd(monto_recibido))
    k4.metric("Saldo total", usd(sum(saldos.values())))

    st.markdown("#### Requiere atención")
    if not atencion:
        st.markdown(
            '<div class="alerta ok"><div class="alerta-t">Sin pendientes</div>'
            '<div class="alerta-d">Todo está al día.</div></div>',
            unsafe_allow_html=True,
        )
    else:
        h1, h2 = st.columns([4, 1.6])
        h1.caption(f"{total_pend} pendientes en {len(atencion)} becado(s)")
        h2.button(
            f"Ver todos ({total_pend})", key="inicio_ver_todos", on_click=ir_a,
            args=("Pendientes",), use_container_width=True,
        )
        for b, temas in atencion[:5]:
            c1, c2, c3 = st.columns([2.4, 5, 1.2])
            c1.markdown(f"**{b['nombre']}**")
            c2.caption(" · ".join(t for _, t, _ in temas))
            c3.button(
                "Abrir", key=f"at_{b['id']}", on_click=ir_a,
                args=("Perfil del becado", b["id"], temas[0][2]),
                use_container_width=True,
            )

    st.markdown("#### Accesos rápidos")
    q1, q2, q3 = st.columns(3)
    q1.button("Registrar donaciones del mes", key="q_don", on_click=ir_a,
              args=("Donaciones del mes",), use_container_width=True)
    q2.button("Nuevo becado", key="q_nuevo", on_click=ir_a,
              args=("Nuevo becado",), use_container_width=True)
    q3.button("Ver análisis", key="q_ana", on_click=ir_a,
              args=("Análisis",), use_container_width=True)


# =====================================================================
# PENDIENTES (LISTA COMPLETA)
# =====================================================================
if seccion == "Pendientes":
    st.subheader("Pendientes")
    if not atencion:
        st.markdown(
            '<div class="alerta ok"><div class="alerta-t">Sin pendientes</div>'
            '<div class="alerta-d">Todo está al día.</div></div>',
            unsafe_allow_html=True,
        )
    else:
        conteo = {t: 0 for t in TIPOS}
        for _, temas in atencion:
            for tipo, _, _ in temas:
                conteo[tipo] += 1

        filtro_tipo = st.selectbox(
            "Filtrar por tipo", ["Todos"] + [t for t in TIPOS if conteo[t]],
            format_func=lambda t: (
                f"Todos ({total_pend})" if t == "Todos" else f"{t} ({conteo[t]})"
            ),
        )

        filas_p = []
        for b, temas in atencion:
            mostrados = [x for x in temas if filtro_tipo == "Todos" or x[0] == filtro_tipo]
            if mostrados:
                filas_p.append((b, mostrados))

        st.caption(
            f"{sum(len(m) for _, m in filas_p)} pendientes en {len(filas_p)} becado(s)"
        )
        for b, mostrados in filas_p:
            c1, c2, c3 = st.columns([2.4, 5, 1.2])
            c1.markdown(f"**{b['nombre']}**")
            c2.caption(" · ".join(t for _, t, _ in mostrados))
            c3.button(
                "Abrir", key=f"pd_{b['id']}", on_click=ir_a,
                args=("Perfil del becado", b["id"], mostrados[0][2]),
                use_container_width=True,
            )


# =====================================================================
# BECADOS (LISTA)
# =====================================================================
if seccion == "Becados":
    st.subheader("Becados")
    f1, f2 = st.columns([2, 1])
    texto = f1.text_input("Buscar por nombre, carrera o establecimiento")
    filtro = f2.selectbox("Estado", ["Todos"] + ESTADOS)

    filas, ids_filas = [], []
    for b in becados:
        if filtro != "Todos" and b["estado"] != filtro:
            continue
        contenido = " ".join(
            str(b.get(k) or "") for k in ("nombre", "carrera", "establecimiento")
        ).lower()
        if texto.strip().lower() not in contenido:
            continue
        ids_filas.append(b["id"])
        filas.append({
            "nombre": b["nombre"],
            "edad": b["edad"],
            "carrera": b["carrera"],
            "establecimiento": b["establecimiento"],
            "estado": b["estado"],
            "fecha_ingreso": b["fecha_ingreso"],
            "patrocinador": pat_nombres.get(b.get("patrocinador_id"), "Sin asignar"),
            "monto_mensual": b["monto_mensual"],
            "saldo": saldos.get(b["id"], 0.0),
        })

    st.caption(f"Mostrando {len(filas)} de {len(becados)} becados. Seleccione una fila para abrir su perfil.")
    if filas:
        evento = st.dataframe(
            pd.DataFrame(filas), hide_index=True, width="stretch",
            column_config=CFG_BECADOS, on_select="rerun",
            selection_mode="single-row", key="tabla_becados",
        )
        seleccion = evento.selection.rows
        if seleccion:
            idx = seleccion[0]
            st.button(
                f"Abrir perfil de {filas[idx]['nombre']}", type="primary", key="abrir_sel",
                on_click=ir_a, args=("Perfil del becado", ids_filas[idx], "Resumen"),
            )
    else:
        st.info("No hay becados que coincidan con la búsqueda.")


# =====================================================================
# PERFIL DEL BECADO
# =====================================================================
if seccion == "Perfil del becado":
    st.subheader("Perfil del becado")
    if not becados:
        st.info("Primero registre un becado.")
    else:
        if st.session_state.get("perfil_becado") not in nombres:
            st.session_state["perfil_becado"] = becados[0]["id"]
        if "perfil_vista" not in st.session_state:
            st.session_state["perfil_vista"] = "Resumen"

        bid_p = st.selectbox(
            "Becado", options=list(nombres.keys()),
            format_func=lambda i: nombres[i], key="perfil_becado",
        )
        b = next(x for x in becados if x["id"] == bid_p)
        pat_actual = pat_nombres.get(b.get("patrocinador_id"))

        foto = url_firmada(b["foto_url"]) if b.get("foto_url") else None
        if foto:
            img = f'<img class="foto-nino" src="{html.escape(foto)}">'
        else:
            img = '<div class="foto-nino foto-vacia">Sin foto</div>'
        sub = html.escape(b["carrera"] or "Carrera por definir")
        if b.get("establecimiento"):
            sub += f" · {html.escape(b['establecimiento'])}"
        st.markdown(
            f'<div class="hero">{img}<div>'
            f'<div class="hero-etiqueta">Becado(a)</div>'
            f'<div class="hero-nombre">{html.escape(b["nombre"])}</div>'
            f'<div class="hero-sub">{sub}</div></div></div>',
            unsafe_allow_html=True,
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Saldo actual", usd(saldos.get(bid_p, 0.0)))
        m2.metric("Patrocinador", pat_actual or "Sin asignar")
        m3.metric("Estado", (b["estado"] or "-").capitalize())
        m4.metric("Ingreso", fmt_fecha(b.get("fecha_ingreso")))

        vista = st.segmented_control(
            "Sección", VISTAS, key="perfil_vista", label_visibility="collapsed"
        ) or "Resumen"

        # ---------- Resumen ----------
        if vista == "Resumen":
            don_p = (
                sb.table("donaciones").select("mes, monto, llego, fecha_recibida")
                .eq("becado_id", bid_p).order("mes", desc=True).execute().data
            )
            gas_p = (
                sb.table("gastos")
                .select("fecha, monto, concepto, detalle, recibo_url, monto_gtq, tipo_cambio")
                .eq("becado_id", bid_p).order("fecha", desc=True).execute().data
            )
            fondo = float(b.get("saldo_inicial") or 0)
            recibido = sum(float(d["monto"] or 0) for d in don_p if d["llego"])
            gastado = sum(float(g["monto"] or 0) for g in gas_p)

            r1, r2, r3 = st.columns(3)
            r1.metric("Fondo inicial", usd(fondo))
            r2.metric("Donaciones recibidas", usd(recibido))
            r3.metric("Gastos", usd(gastado))

            ca, cb = st.columns(2)
            with ca:
                st.markdown("#### Últimas donaciones")
                if don_p:
                    st.dataframe(don_p[:6], hide_index=True, width="stretch", column_config=CFG_DON)
                else:
                    st.info("Sin donaciones registradas.")
            with cb:
                st.markdown("#### Últimos gastos")
                if gas_p:
                    st.dataframe(
                        [{k: g.get(k) for k in ("fecha", "monto", "concepto", "detalle")}
                         for g in gas_p[:6]],
                        hide_index=True, width="stretch", column_config=CFG_GAS,
                    )
                else:
                    st.info("Sin gastos registrados.")

            st.markdown("#### Documentos")
            d1, d2 = st.columns(2)
            with d1:
                st.caption("Ficha del becado: datos y notas, sin dinero. Puede entregarse al patrocinador.")
                if st.button("Preparar ficha", key="btn_ficha"):
                    with st.spinner("Preparando documento..."):
                        try:
                            notas_r = (
                                sb.table("notas").select("periodo, comentario, foto_url, creado_en")
                                .eq("becado_id", bid_p).order("creado_en", desc=True).execute().data
                            )
                            st.session_state["pdf_ficha"] = (bid_p, pdf_ficha(b, pat_actual, notas_r))
                        except Exception as e:
                            st.error(f"No se pudo preparar el documento: {e}")
                listo = st.session_state.get("pdf_ficha")
                if listo and listo[0] == bid_p:
                    st.download_button(
                        "Descargar ficha (PDF)", data=listo[1],
                        file_name=nombre_archivo("Ficha", b["nombre"]),
                        mime="application/pdf", key="dl_ficha",
                    )
            with d2:
                st.caption("Estado de cuenta: fondo, donaciones, gastos y saldo. Uso interno.")
                if st.button("Preparar estado de cuenta", key="btn_estado"):
                    with st.spinner("Preparando documento..."):
                        try:
                            st.session_state["pdf_estado"] = (
                                bid_p, pdf_estado(b, pat_actual, don_p, gas_p)
                            )
                        except Exception as e:
                            st.error(f"No se pudo preparar el documento: {e}")
                listo = st.session_state.get("pdf_estado")
                if listo and listo[0] == bid_p:
                    st.download_button(
                        "Descargar estado de cuenta (PDF)", data=listo[1],
                        file_name=nombre_archivo("Estado_de_cuenta", b["nombre"]),
                        mime="application/pdf", key="dl_estado",
                    )
            st.caption("Si registra movimientos nuevos, vuelva a preparar el documento para incluirlos.")

        # ---------- Donaciones ----------
        if vista == "Donaciones":
            st.markdown("#### Registrar donación")
            with st.form("p_form_don"):
                mes_d = st.date_input("Mes de la donación", value=hoy)
                monto_d = st.number_input(
                    "Monto ($)", min_value=0.0,
                    value=float(b["monto_mensual"] or 0), step=5.0,
                )
                llego = st.checkbox("La donación ya fue recibida")
                fecha_rec = st.date_input("Fecha de recepción", value=hoy)
                ok_don = st.form_submit_button("Guardar donación", type="primary")
            if ok_don:
                try:
                    sb.table("donaciones").upsert({
                        "becado_id": bid_p,
                        "mes": mes_d.replace(day=1).isoformat(),
                        "monto": monto_d,
                        "llego": llego,
                        "fecha_recibida": fecha_rec.isoformat() if llego else None,
                    }, on_conflict="becado_id,mes").execute()
                    aviso_y_recargar("Donación guardada.")
                except Exception as e:
                    st.error(f"No se pudo guardar: {e}")

            hist = (
                sb.table("donaciones").select("mes, monto, llego, fecha_recibida")
                .eq("becado_id", bid_p).order("mes", desc=True).execute().data
            )
            if hist:
                st.markdown("#### Historial")
                st.dataframe(hist, hide_index=True, width="stretch", column_config=CFG_DON)

        # ---------- Gastos ----------
        if vista == "Gastos":
            st.markdown("#### Registrar gasto")
            moneda = st.radio(
                "Moneda del pago", ["Dólares (USD)", "Quetzales (GTQ)"],
                horizontal=True, key="gasto_moneda",
            )
            en_gtq = moneda.startswith("Quetzales")
            with st.form("p_form_gasto", clear_on_submit=True):
                fecha_g = st.date_input("Fecha del pago", value=hoy)
                if en_gtq:
                    monto_g = st.number_input(
                        "Monto pagado (Q)", min_value=0.0, value=0.0, step=1.0
                    )
                    tipo_cambio = st.number_input(
                        "Tipo de cambio (quetzales por 1 dólar)",
                        min_value=5.0, max_value=10.0,
                        value=TIPO_CAMBIO_SUGERIDO, step=0.01, format="%.4f",
                    )
                    st.caption(
                        "El sistema descuenta del saldo el equivalente en dólares "
                        "(quetzales ÷ tipo de cambio). Use el tipo de cambio con el que "
                        "realmente cambió el dinero."
                    )
                else:
                    monto_g = st.number_input(
                        "Monto pagado ($)", min_value=0.0, value=0.0, step=1.0
                    )
                    tipo_cambio = None
                concepto = st.selectbox(
                    "Concepto",
                    ["Colegiatura", "Útiles", "Uniforme", "Transporte", "Alimentación", "Otro"],
                )
                detalle = st.text_input("Detalle (ej. cuota de enero, libros de Matemática)")
                recibo = st.file_uploader(
                    "Comprobante o recibo (opcional)", type=["png", "jpg", "jpeg", "pdf"]
                )
                ok_gas = st.form_submit_button("Guardar gasto", type="primary")
            if ok_gas:
                if monto_g <= 0:
                    st.error("El monto debe ser mayor que 0.")
                else:
                    try:
                        if en_gtq:
                            monto_usd = round(monto_g / tipo_cambio, 2)
                            extra = {"monto_gtq": monto_g, "tipo_cambio": tipo_cambio}
                            mensaje = (
                                f"Gasto guardado: Q{monto_g:,.2f} equivalen a "
                                f"{usd(monto_usd)} (tipo de cambio {tipo_cambio:.2f})."
                            )
                        else:
                            monto_usd = monto_g
                            extra = {}
                            mensaje = "Gasto guardado."
                        ruta = subir_archivo(recibo, bid_p, "recibos") if recibo else None
                        sb.table("gastos").insert({
                            "becado_id": bid_p,
                            "fecha": fecha_g.isoformat(),
                            "monto": monto_usd,
                            "concepto": concepto,
                            "detalle": detalle.strip() or None,
                            "recibo_url": ruta,
                            **extra,
                        }).execute()
                        aviso_y_recargar(mensaje)
                    except Exception as e:
                        st.error(f"No se pudo guardar: {e}")

            gastos = (
                sb.table("gastos")
                .select("fecha, monto, concepto, detalle, recibo_url, monto_gtq, tipo_cambio")
                .eq("becado_id", bid_p).order("fecha", desc=True).execute().data
            )
            if gastos:
                st.markdown("#### Historial")
                st.dataframe(
                    [{k: g.get(k) for k in COLS_GASTO} for g in gastos],
                    hide_index=True, width="stretch", column_config=CFG_GAS,
                )
                for g in gastos:
                    if g["recibo_url"]:
                        etiqueta = f"Comprobante: {g['fecha']} · {g['concepto']} · ${g['monto']}"
                        if g.get("monto_gtq"):
                            etiqueta += f" (Q{float(g['monto_gtq']):,.2f})"
                        with st.expander(etiqueta):
                            mostrar_archivo(g["recibo_url"])

        # ---------- Notas ----------
        if vista == "Notas":
            st.markdown("#### Registrar notas")
            with st.form("p_form_nota", clear_on_submit=True):
                periodo = st.text_input("Período (ej. Quarter 1 - 2027)")
                comentario = st.text_area("Comentario (opcional)")
                foto_n = st.file_uploader(
                    "Fotografía o PDF de las notas", type=["png", "jpg", "jpeg", "pdf"]
                )
                ok_nota = st.form_submit_button("Guardar notas", type="primary")
            if ok_nota:
                if not periodo.strip():
                    st.error("El período es obligatorio.")
                elif not foto_n:
                    st.error("Suba la fotografía o el PDF de las notas.")
                else:
                    try:
                        ruta = subir_archivo(foto_n, bid_p, "notas")
                        sb.table("notas").insert({
                            "becado_id": bid_p,
                            "periodo": periodo.strip(),
                            "comentario": comentario.strip() or None,
                            "foto_url": ruta,
                        }).execute()
                        aviso_y_recargar("Notas guardadas.")
                    except Exception as e:
                        st.error(f"No se pudo guardar: {e}")

            st.caption(
                "Recuerde: el período y el comentario los lee el patrocinador en inglés. "
                "Escríbalos en inglés."
            )

            notas = (
                sb.table("notas").select("periodo, comentario, foto_url, creado_en")
                .eq("becado_id", bid_p).order("creado_en", desc=True).execute().data
            )
            if notas:
                st.markdown("#### Historial")
            for n in notas:
                with st.expander(n["periodo"]):
                    if n["comentario"]:
                        st.write(n["comentario"])
                    if n["foto_url"]:
                        mostrar_archivo(n["foto_url"])

        # ---------- Datos ----------
        if vista == "Datos":
            st.markdown("#### Datos del becado")
            ingreso_actual = (
                date.fromisoformat(b["fecha_ingreso"]) if b.get("fecha_ingreso") else hoy
            )
            estado_actual = b["estado"] if b["estado"] in ESTADOS else "activo"
            opciones_p = [None] + list(pat_nombres.keys())
            actual_id = b.get("patrocinador_id")

            with st.form(f"p_form_edit_{bid_p}"):
                e_nombre = st.text_input("Nombre completo", value=b["nombre"])
                c1, c2, c3 = st.columns(3)
                e_edad = c1.number_input(
                    "Edad", min_value=10, max_value=30, value=int(b["edad"] or 16)
                )
                e_estado = c2.selectbox("Estado", ESTADOS, index=ESTADOS.index(estado_actual))
                e_ingreso = c3.date_input("Fecha de ingreso", value=ingreso_actual)
                e_carrera = st.text_input("Carrera", value=b["carrera"] or "")
                e_estab = st.text_input("Establecimiento", value=b["establecimiento"] or "")
                c4, c5 = st.columns(2)
                e_monto = c4.number_input(
                    "Aporte mensual ($)", min_value=0.0,
                    value=float(b["monto_mensual"] or 0), step=5.0,
                )
                e_saldo = c5.number_input(
                    "Fondo acumulado antes de ingresar ($)", min_value=0.0,
                    value=float(b["saldo_inicial"] or 0), step=1.0,
                )
                e_pat = st.selectbox(
                    "Patrocinador", options=opciones_p,
                    index=opciones_p.index(actual_id) if actual_id in opciones_p else 0,
                    format_func=lambda i: "Sin patrocinador" if i is None else pat_nombres[i],
                )
                e_foto = st.file_uploader(
                    "Cambiar fotografía (opcional)", type=["png", "jpg", "jpeg"],
                    key=f"p_foto_{bid_p}",
                )
                st.caption(
                    "Nota: si modifica el fondo acumulado, el saldo actual del becado cambia también."
                )
                ok_edit = st.form_submit_button("Guardar cambios", type="primary")

            if ok_edit:
                if not e_nombre.strip():
                    st.error("El nombre es obligatorio.")
                else:
                    try:
                        cambios = {
                            "nombre": e_nombre.strip(),
                            "edad": int(e_edad),
                            "estado": e_estado,
                            "fecha_ingreso": e_ingreso.isoformat(),
                            "carrera": e_carrera.strip() or None,
                            "establecimiento": e_estab.strip() or None,
                            "monto_mensual": e_monto,
                            "saldo_inicial": e_saldo,
                            "patrocinador_id": e_pat,
                        }
                        if e_foto:
                            cambios["foto_url"] = subir_foto_perfil(e_foto, bid_p)
                        sb.table("becados").update(cambios).eq("id", bid_p).execute()
                        aviso_y_recargar(f"Se actualizó a {e_nombre.strip()}.")
                    except Exception as e:
                        st.error(f"No se pudo guardar: {e}")


# =====================================================================
# DONACIONES DEL MES (TABLA EDITABLE)
# =====================================================================
if seccion == "Donaciones del mes":
    st.subheader("Donaciones del mes")
    if not activos:
        st.info("No hay becados activos.")
    else:
        claves = []
        y, m = hoy.year, hoy.month
        for _ in range(12):
            claves.append(date(y, m, 1))
            m -= 1
            if m == 0:
                m, y = 12, y - 1
        mes_sel = st.selectbox(
            "Mes", claves,
            format_func=lambda d: f"{MESES[d.month - 1].capitalize()} {d.year}",
        )
        mes_iso = mes_sel.isoformat()
        existentes = {
            d["becado_id"]: d
            for d in sb.table("donaciones").select("*").eq("mes", mes_iso).execute().data
        }

        filas = []
        for b in activos:
            d = existentes.get(b["id"])
            filas.append({
                "Becado": b["nombre"],
                "Aporte ($)": float(d["monto"]) if d else float(b["monto_mensual"] or 0),
                "Recibida": bool(d["llego"]) if d else False,
                "Fecha de recepción": d.get("fecha_recibida") if d else None,
            })
        df = pd.DataFrame(filas)
        df["Fecha de recepción"] = pd.to_datetime(df["Fecha de recepción"])

        esperado = float(df["Aporte ($)"].sum())
        recibido = float(df.loc[df["Recibida"], "Aporte ($)"].sum())
        n_rec = int(df["Recibida"].sum())

        s1, s2, s3 = st.columns(3)
        s1.metric("Recibidas", f"{n_rec} de {len(df)}")
        s2.metric("Monto recibido", usd(recibido))
        s3.metric("Pendiente", usd(esperado - recibido))

        st.caption("Marque la casilla de cada donación recibida y presione Guardar cambios.")
        editado = st.data_editor(
            df, hide_index=True, width="stretch", num_rows="fixed",
            disabled=["Becado"], key=f"ed_don_{mes_iso}",
            column_config={
                "Aporte ($)": st.column_config.NumberColumn(
                    "Aporte ($)", min_value=0.0, step=1.0, format="$%.2f"
                ),
                "Recibida": st.column_config.CheckboxColumn("Recibida"),
                "Fecha de recepción": st.column_config.DateColumn(
                    "Fecha de recepción", format="DD/MM/YYYY"
                ),
            },
        )

        if st.button("Guardar cambios", type="primary", key="guardar_don_mes"):
            try:
                for i, b in enumerate(activos):
                    fila = editado.iloc[i]
                    recibida = bool(fila["Recibida"])
                    aporte = fila["Aporte ($)"]
                    aporte = 0.0 if pd.isna(aporte) else float(aporte)
                    f = fila["Fecha de recepción"]
                    f = None if pd.isna(f) else f.date()
                    if recibida and f is None:
                        f = hoy
                    if not recibida:
                        f = None
                    if existentes.get(b["id"]) is None and not recibida:
                        continue
                    sb.table("donaciones").upsert({
                        "becado_id": b["id"],
                        "mes": mes_iso,
                        "monto": aporte,
                        "llego": recibida,
                        "fecha_recibida": f.isoformat() if f else None,
                    }, on_conflict="becado_id,mes").execute()
                aviso_y_recargar("Donaciones guardadas.")
            except Exception as e:
                st.error(f"No se pudo guardar: {e}")


# =====================================================================
# NUEVO BECADO
# =====================================================================
if seccion == "Nuevo becado":
    st.subheader("Registrar nuevo becado")
    opciones_n = [None] + list(pat_nombres.keys())
    with st.form("nuevo_becado", clear_on_submit=True):
        nombre = st.text_input("Nombre completo")
        c1, c2, c3 = st.columns(3)
        edad = c1.number_input("Edad", min_value=10, max_value=30, value=16)
        estado = c2.selectbox("Estado", ESTADOS)
        f_ingreso = c3.date_input("Fecha de ingreso", value=hoy)
        carrera = st.text_input("Carrera (ej. Bachillerato en Computación)")
        establecimiento = st.text_input("Establecimiento donde estudia")
        c4, c5 = st.columns(2)
        monto = c4.number_input("Aporte mensual ($)", min_value=0.0, value=50.0, step=5.0)
        saldo_ini = c5.number_input(
            "Fondo acumulado antes de ingresar ($)", min_value=0.0, value=0.0, step=1.0
        )
        pat_n = st.selectbox(
            "Patrocinador (opcional)", options=opciones_n,
            format_func=lambda i: "Sin patrocinador" if i is None else pat_nombres[i],
        )
        foto_nueva = st.file_uploader("Fotografía del becado (opcional)", type=["png", "jpg", "jpeg"])
        guardar = st.form_submit_button("Guardar becado", type="primary")

    if guardar:
        if not nombre.strip():
            st.error("El nombre es obligatorio.")
        else:
            try:
                res = sb.table("becados").insert({
                    "nombre": nombre.strip(),
                    "edad": int(edad),
                    "estado": estado,
                    "fecha_ingreso": f_ingreso.isoformat(),
                    "carrera": carrera.strip() or None,
                    "establecimiento": establecimiento.strip() or None,
                    "monto_mensual": monto,
                    "saldo_inicial": saldo_ini,
                    "patrocinador_id": pat_n,
                }).execute()
                nuevo_id = res.data[0]["id"]
                if foto_nueva:
                    ruta = subir_foto_perfil(foto_nueva, nuevo_id)
                    sb.table("becados").update({"foto_url": ruta}).eq("id", nuevo_id).execute()
                st.success(f"Se registró a {nombre.strip()}.")
                st.button(
                    "Abrir perfil", key="abrir_nuevo", on_click=ir_a,
                    args=("Perfil del becado", nuevo_id, "Resumen"),
                )
            except Exception as e:
                st.error(f"No se pudo guardar: {e}")


# =====================================================================
# PATROCINADORES
# =====================================================================
if seccion == "Patrocinadores":
    st.subheader("Patrocinadores")
    with st.form("nuevo_pat", clear_on_submit=True):
        p_nombre = st.text_input("Nombre del patrocinador")
        p_correo = st.text_input("Correo (opcional)")
        ok_pat = st.form_submit_button("Registrar patrocinador", type="primary")

    if ok_pat:
        if not p_nombre.strip():
            st.error("El nombre es obligatorio.")
        else:
            try:
                sb.table("patrocinadores").insert({
                    "nombre": p_nombre.strip(),
                    "correo": p_correo.strip() or None,
                }).execute()
                aviso_y_recargar(f"Se registró a {p_nombre.strip()}.")
            except Exception as e:
                st.error(f"No se pudo guardar: {e}")

    if patrocinadores and becados:
        st.markdown("#### Asignar becado a un patrocinador")
        opciones_a = [None] + list(pat_nombres.keys())
        a_becado = st.selectbox(
            "Becado", options=list(nombres.keys()),
            format_func=lambda i: nombres[i], key="asig_becado",
        )
        b_sel = next(x for x in becados if x["id"] == a_becado)
        actual_id = b_sel.get("patrocinador_id")
        st.caption(
            f"Patrocinador actual: {pat_nombres[actual_id]}"
            if actual_id in pat_nombres else "Patrocinador actual: ninguno"
        )
        with st.form(f"asignar_pat_{a_becado}"):
            a_pat = st.selectbox(
                "Patrocinador", options=opciones_a,
                index=opciones_a.index(actual_id) if actual_id in opciones_a else 0,
                format_func=lambda i: "Sin patrocinador" if i is None else pat_nombres[i],
            )
            ok_asig = st.form_submit_button("Asignar", type="primary")
        if ok_asig:
            try:
                sb.table("becados").update({"patrocinador_id": a_pat}).eq(
                    "id", a_becado
                ).execute()
                aviso_y_recargar("Asignación guardada.")
            except Exception as e:
                st.error(f"No se pudo asignar: {e}")

    if patrocinadores:
        st.markdown("#### Enlaces de seguimiento")
        for p in patrocinadores:
            apoya = [b for b in becados if b.get("patrocinador_id") == p["id"]]
            nombres_apoya = ", ".join(b["nombre"] for b in apoya) or "sin asignar"
            with st.expander(f"{p['nombre']}  ·  apoya a: {nombres_apoya}"):
                st.code(f"{APP_URL}/?t={p['token_acceso']}", language=None)
                st.caption("Quien tenga este enlace ve únicamente a los becados de este patrocinador.")
                for b in apoya:
                    st.button(
                        f"Abrir perfil de {b['nombre']}", key=f"pp_{p['id']}_{b['id']}",
                        on_click=ir_a, args=("Perfil del becado", b["id"], "Resumen"),
                    )


# =====================================================================
# ANÁLISIS
# =====================================================================
if seccion == "Análisis":
    st.subheader("Análisis")
    if not becados:
        st.info("Primero registre un becado.")
    else:
        f1, f2 = st.columns([2, 1])
        elegidos = f1.multiselect(
            "Becados", options=list(nombres.keys()),
            default=[b["id"] for b in activos], format_func=lambda i: nombres[i],
        )
        periodo = f2.selectbox(
            "Período", ["Últimos 3 meses", "Últimos 6 meses", "Últimos 12 meses", "Últimos 24 meses"],
            index=2,
        )
        n_meses = int(periodo.split()[1])
        y, m = hoy.year, hoy.month - (n_meses - 1)
        while m <= 0:
            m += 12
            y -= 1
        desde = date(y, m, 1).isoformat()

        if not elegidos:
            st.info("Seleccione al menos un becado.")
        else:
            NAVY, DORADO = "#0F2A43", "#B08D57"

            def estilo(grafica):
                return (
                    grafica.configure_axis(
                        labelColor="#5B6B7B", titleColor="#5B6B7B",
                        gridColor="#EEF1F5", domainColor="#D5DCE4",
                    ).configure_view(strokeWidth=0)
                )

            gas = [
                g for g in sb.table("gastos").select("becado_id, concepto, monto, fecha").execute().data
                if g["becado_id"] in elegidos and str(g["fecha"]) >= desde
            ]
            don = [
                d for d in sb.table("donaciones").select("becado_id, mes, monto, llego").execute().data
                if d["llego"] and d["becado_id"] in elegidos and str(d["mes"]) >= desde
            ]
            total_don = sum(float(d["monto"] or 0) for d in don)
            total_gas = sum(float(g["monto"] or 0) for g in gas)

            a1, a2, a3 = st.columns(3)
            a1.metric("Aportes recibidos", usd(total_don))
            a2.metric("Gastos", usd(total_gas))
            a3.metric("Diferencia", usd(total_don - total_gas))

            st.markdown("#### Saldo por becado")
            df_saldo = pd.DataFrame(
                [{"Becado": nombres[i], "Saldo (USD)": saldos.get(i, 0.0)} for i in elegidos]
            )
            g1 = (
                alt.Chart(df_saldo)
                .mark_bar(color=NAVY, cornerRadiusEnd=3)
                .encode(
                    x=alt.X("Saldo (USD):Q", title="Saldo (USD)"),
                    y=alt.Y("Becado:N", sort="-x", title=None),
                    tooltip=["Becado", alt.Tooltip("Saldo (USD):Q", format="$,.2f")],
                )
                .properties(height=max(120, 34 * len(df_saldo) + 30))
            )
            st.altair_chart(estilo(g1), width="stretch")

            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown("#### Gastos por concepto")
                if gas:
                    df_g = pd.DataFrame(gas)
                    df_g["monto"] = df_g["monto"].astype(float)
                    df_g = df_g.groupby("concepto", as_index=False)["monto"].sum()
                    df_g.columns = ["Concepto", "Total (USD)"]
                    g2 = (
                        alt.Chart(df_g)
                        .mark_bar(color=DORADO, cornerRadiusEnd=3)
                        .encode(
                            x=alt.X("Concepto:N", sort="-y", title=None,
                                    axis=alt.Axis(labelAngle=-30)),
                            y=alt.Y("Total (USD):Q", title="Total (USD)"),
                            tooltip=["Concepto", alt.Tooltip("Total (USD):Q", format="$,.2f")],
                        )
                        .properties(height=280)
                    )
                    st.altair_chart(estilo(g2), width="stretch")
                else:
                    st.info("Sin gastos en el período.")

            with col_b:
                st.markdown("#### Aportes recibidos por mes")
                claves_m = []
                y2, m2 = hoy.year, hoy.month
                for _ in range(n_meses):
                    claves_m.append(f"{y2}-{m2:02d}")
                    m2 -= 1
                    if m2 == 0:
                        m2, y2 = 12, y2 - 1
                claves_m.reverse()
                etiquetas = {
                    k: f"{MESES[int(k[5:]) - 1][:3].capitalize()} {k[:4]}" for k in claves_m
                }
                totales = {k: 0.0 for k in claves_m}
                for d in don:
                    k = str(d["mes"])[:7]
                    if k in totales:
                        totales[k] += float(d["monto"] or 0)
                if any(v > 0 for v in totales.values()):
                    df_m = pd.DataFrame(
                        [{"Mes": etiquetas[k], "Aportes (USD)": totales[k]} for k in claves_m]
                    )
                    g3 = (
                        alt.Chart(df_m)
                        .mark_bar(color=NAVY, cornerRadiusEnd=3)
                        .encode(
                            x=alt.X("Mes:N", sort=[etiquetas[k] for k in claves_m], title=None,
                                    axis=alt.Axis(labelAngle=-45)),
                            y=alt.Y("Aportes (USD):Q", title="Aportes (USD)"),
                            tooltip=["Mes", alt.Tooltip("Aportes (USD):Q", format="$,.2f")],
                        )
                        .properties(height=280)
                    )
                    st.altair_chart(estilo(g3), width="stretch")
                else:
                    st.info("Sin aportes recibidos en el período.")


# =====================================================================
# MI CUENTA
# =====================================================================
if seccion == "Mi cuenta":
    st.subheader("Mi cuenta")
    st.caption(f"Sesión iniciada como {st.session_state.user.email}")
    st.markdown("#### Cambiar contraseña")
    with st.form("form_clave", clear_on_submit=True):
        nueva = st.text_input("Nueva contraseña", type="password")
        repetir = st.text_input("Repetir nueva contraseña", type="password")
        ok_clave = st.form_submit_button("Cambiar contraseña", type="primary")

    if ok_clave:
        if len(nueva) < 8:
            st.error("La contraseña debe tener al menos 8 caracteres.")
        elif nueva != repetir:
            st.error("Las contraseñas no coinciden.")
        else:
            try:
                sb.auth.update_user({"password": nueva})
                st.success("Su contraseña fue actualizada.")
            except Exception as e:
                st.error(f"No se pudo cambiar la contraseña: {e}")
