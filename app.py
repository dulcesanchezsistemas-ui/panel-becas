import os
import uuid
import streamlit as st
from datetime import date
from supabase import create_client

st.set_page_config(page_title="Panel de Becas", page_icon="🎓", layout="wide")

BUCKET = "documentos"
ESTADOS = ["activo", "postulante", "retirado"]
APP_URL = st.secrets.get("APP_URL", "http://localhost:8501").rstrip("/")

if "sb" not in st.session_state:
    st.session_state.sb = create_client(
        st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"]
    )
sb = st.session_state.sb


# ---------------- UTILIDADES ----------------
def subir_archivo(archivo, becado_id, carpeta):
    """Sube un archivo al bucket privado y devuelve su ruta."""
    ext = os.path.splitext(archivo.name)[1].lower() or ".bin"
    ruta = f"{becado_id}/{carpeta}/{uuid.uuid4().hex}{ext}"
    sb.storage.from_(BUCKET).upload(
        ruta, archivo.getvalue(), file_options={"content-type": archivo.type}
    )
    return ruta


def mostrar_archivo(ruta, cliente=None):
    """Muestra un archivo privado con un enlace temporal (1 hora)."""
    cliente = cliente or sb
    r = cliente.storage.from_(BUCKET).create_signed_url(ruta, 3600)
    url = r.get("signedURL") or r.get("signedUrl")
    if not url:
        st.warning("No se pudo cargar el archivo.")
    elif ruta.lower().endswith(".pdf"):
        st.link_button("Abrir PDF", url)
    else:
        st.image(url, width=420)


def saldo_de(becado_id):
    r = sb.table("saldo_becados").select("saldo").eq("id", becado_id).execute().data
    return float(r[0]["saldo"]) if r else 0.0


# ---------------- PÁGINA DEL PATROCINADOR (solo lectura, sin dinero) ----------------
def vista_patrocinador(token):
    try:
        uuid.UUID(token)
    except ValueError:
        st.error("Este link no es válido.")
        return

    adm = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_SECRET_KEY"])
    pat = (
        adm.table("patrocinadores").select("id, nombre")
        .eq("token_acceso", token).execute().data
    )
    if not pat:
        st.error("Este link no es válido o ya no está activo.")
        return
    pat = pat[0]

    st.title("🎓 Seguimiento de tu becado")
    st.caption(f"Hola, {pat['nombre']}. Gracias por tu apoyo.")

    ninos = (
        adm.table("becados")
        .select("id, nombre, edad, carrera, establecimiento, estado, fecha_ingreso")
        .eq("patrocinador_id", pat["id"]).order("nombre").execute().data
    )
    if not ninos:
        st.info("Todavía no hay becados asignados a tu cuenta.")
        return

    for n in ninos:
        st.header(n["nombre"])
        c1, c2, c3 = st.columns(3)
        c1.metric("Edad", n["edad"] or "-")
        c2.metric("Estado", (n["estado"] or "-").capitalize())
        c3.metric("Ingreso", n["fecha_ingreso"] or "-")
        st.write(f"**Carrera:** {n['carrera'] or '-'}")
        st.write(f"**Establecimiento:** {n['establecimiento'] or '-'}")

        st.subheader("📝 Notas y avance")
        notas = (
            adm.table("notas").select("periodo, comentario, foto_url, creado_en")
            .eq("becado_id", n["id"]).order("creado_en", desc=True).execute().data
        )
        if not notas:
            st.info("Aún no hay notas registradas.")
        for nota in notas:
            with st.expander(nota["periodo"]):
                if nota["comentario"]:
                    st.write(nota["comentario"])
                if nota["foto_url"]:
                    mostrar_archivo(nota["foto_url"], adm)
        st.divider()


token = st.query_params.get("t")
if token:
    vista_patrocinador(token)
    st.stop()


# ---------------- LOGIN DEL EQUIPO ----------------
def pantalla_login():
    st.title("🎓 Panel de Becas")
    with st.form("login"):
        correo = st.text_input("Correo")
        clave = st.text_input("Contraseña", type="password")
        entrar = st.form_submit_button("Entrar")
    if entrar:
        try:
            res = sb.auth.sign_in_with_password({"email": correo, "password": clave})
            st.session_state.user = res.user
            st.rerun()
        except Exception:
            st.error("Correo o contraseña incorrectos.")


if "user" not in st.session_state:
    pantalla_login()
    st.stop()

st.sidebar.write(f"Sesión: {st.session_state.user.email}")
if st.sidebar.button("Cerrar sesión"):
    sb.auth.sign_out()
    del st.session_state["user"]
    st.rerun()

st.title("Becados")
tab_lista, tab_nuevo, tab_edit, tab_don, tab_gas, tab_notas, tab_pat = st.tabs(
    ["📋 Lista", "➕ Agregar becado", "✏️ Editar becado",
     "💵 Donaciones", "🧾 Gastos", "📝 Notas", "🤝 Patrocinadores"]
)

# ---------------- AGREGAR BECADO ----------------
with tab_nuevo:
    with st.form("nuevo_becado", clear_on_submit=True):
        nombre = st.text_input("Nombre completo")
        c1, c2, c3 = st.columns(3)
        edad = c1.number_input("Edad", min_value=10, max_value=30, value=16)
        estado = c2.selectbox("Estado", ESTADOS)
        f_ingreso = c3.date_input("Fecha de ingreso", value=date.today())
        carrera = st.text_input("Carrera (ej. Bachillerato en Computación)")
        establecimiento = st.text_input("Establecimiento donde estudia")
        c4, c5 = st.columns(2)
        monto = c4.number_input("Aporte mensual ($)", min_value=0.0, value=50.0, step=5.0)
        saldo = c5.number_input(
            "Fondo acumulado antes de ingresar ($)", min_value=0.0, value=0.0, step=1.0
        )
        guardar = st.form_submit_button("Guardar becado")

    if guardar:
        if not nombre.strip():
            st.error("El nombre es obligatorio.")
        else:
            try:
                sb.table("becados").insert({
                    "nombre": nombre.strip(),
                    "edad": int(edad),
                    "estado": estado,
                    "fecha_ingreso": f_ingreso.isoformat(),
                    "carrera": carrera.strip() or None,
                    "establecimiento": establecimiento.strip() or None,
                    "monto_mensual": monto,
                    "saldo_inicial": saldo,
                }).execute()
                st.success(f"Se guardó a {nombre.strip()}.")
            except Exception as e:
                st.error(f"No se pudo guardar: {e}")

# ---------------- DATOS COMUNES ----------------
becados = sb.table("becados").select("*").order("nombre").execute().data
nombres = {b["id"]: b["nombre"] for b in becados}

# ---------------- EDITAR BECADO ----------------
with tab_edit:
    if "aviso" in st.session_state:
        st.success(st.session_state.pop("aviso"))

    if not becados:
        st.info("Primero agrega un becado.")
    else:
        bid_e = st.selectbox(
            "Becado a editar", options=list(nombres.keys()),
            format_func=lambda i: nombres[i], key="edit_becado",
        )
        b = next(x for x in becados if x["id"] == bid_e)
        ingreso_actual = (
            date.fromisoformat(b["fecha_ingreso"]) if b.get("fecha_ingreso") else date.today()
        )
        estado_actual = b["estado"] if b["estado"] in ESTADOS else "activo"

        with st.form(f"form_edit_{bid_e}"):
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
            st.caption(
                "Ojo: si cambias el fondo acumulado, el saldo actual del niño cambia también."
            )
            ok_edit = st.form_submit_button("Guardar cambios")

        if ok_edit:
            if not e_nombre.strip():
                st.error("El nombre es obligatorio.")
            else:
                try:
                    sb.table("becados").update({
                        "nombre": e_nombre.strip(),
                        "edad": int(e_edad),
                        "estado": e_estado,
                        "fecha_ingreso": e_ingreso.isoformat(),
                        "carrera": e_carrera.strip() or None,
                        "establecimiento": e_estab.strip() or None,
                        "monto_mensual": e_monto,
                        "saldo_inicial": e_saldo,
                    }).eq("id", bid_e).execute()
                    st.session_state["aviso"] = f"Se actualizó a {e_nombre.strip()}."
                    st.rerun()
                except Exception as e:
                    st.error(f"No se pudo guardar: {e}")

# ---------------- DONACIONES ----------------
with tab_don:
    if not becados:
        st.info("Primero agrega un becado.")
    else:
        bid = st.selectbox(
            "Becado", options=list(nombres.keys()),
            format_func=lambda i: nombres[i], key="don_becado",
        )
        base = next(x for x in becados if x["id"] == bid)
        with st.form("form_don"):
            mes = st.date_input("Mes de la donación", value=date.today())
            monto_d = st.number_input(
                "Monto ($)", min_value=0.0,
                value=float(base["monto_mensual"] or 0), step=5.0,
            )
            llego = st.checkbox("Ya llegó la donación")
            fecha_rec = st.date_input("Fecha en que llegó", value=date.today())
            ok_don = st.form_submit_button("Guardar donación")

        if ok_don:
            try:
                sb.table("donaciones").upsert({
                    "becado_id": bid,
                    "mes": mes.replace(day=1).isoformat(),
                    "monto": monto_d,
                    "llego": llego,
                    "fecha_recibida": fecha_rec.isoformat() if llego else None,
                }, on_conflict="becado_id,mes").execute()
                st.success("Donación guardada.")
            except Exception as e:
                st.error(f"No se pudo guardar: {e}")

        hist = (
            sb.table("donaciones")
            .select("mes, monto, llego, fecha_recibida")
            .eq("becado_id", bid).order("mes", desc=True).execute().data
        )
        if hist:
            st.dataframe(hist, width="stretch")
        st.metric("Saldo actual", f"${saldo_de(bid):,.2f}")

# ---------------- GASTOS ----------------
with tab_gas:
    if not becados:
        st.info("Primero agrega un becado.")
    else:
        bid_g = st.selectbox(
            "Becado", options=list(nombres.keys()),
            format_func=lambda i: nombres[i], key="gas_becado",
        )
        with st.form("form_gasto", clear_on_submit=True):
            fecha_g = st.date_input("Fecha del pago", value=date.today())
            monto_g = st.number_input("Monto ($)", min_value=0.0, value=0.0, step=1.0)
            concepto = st.selectbox(
                "Concepto",
                ["Colegiatura", "Útiles", "Uniforme", "Transporte", "Alimentación", "Otro"],
            )
            detalle = st.text_input("Detalle (ej. cuota de enero, libros de Matemática)")
            recibo = st.file_uploader(
                "Foto del recibo (opcional)", type=["png", "jpg", "jpeg", "pdf"]
            )
            ok_gas = st.form_submit_button("Guardar gasto")

        if ok_gas:
            if monto_g <= 0:
                st.error("El monto debe ser mayor que 0.")
            else:
                try:
                    ruta = subir_archivo(recibo, bid_g, "recibos") if recibo else None
                    sb.table("gastos").insert({
                        "becado_id": bid_g,
                        "fecha": fecha_g.isoformat(),
                        "monto": monto_g,
                        "concepto": concepto,
                        "detalle": detalle.strip() or None,
                        "recibo_url": ruta,
                    }).execute()
                    st.success("Gasto guardado.")
                except Exception as e:
                    st.error(f"No se pudo guardar: {e}")

        gastos = (
            sb.table("gastos")
            .select("fecha, monto, concepto, detalle, recibo_url")
            .eq("becado_id", bid_g).order("fecha", desc=True).execute().data
        )
        if gastos:
            st.dataframe(
                [{k: v for k, v in g.items() if k != "recibo_url"} for g in gastos],
                width="stretch",
            )
            for g in gastos:
                if g["recibo_url"]:
                    with st.expander(f"Recibo: {g['fecha']} · {g['concepto']} · ${g['monto']}"):
                        mostrar_archivo(g["recibo_url"])
        st.metric("Saldo actual", f"${saldo_de(bid_g):,.2f}")

# ---------------- NOTAS ----------------
with tab_notas:
    if not becados:
        st.info("Primero agrega un becado.")
    else:
        bid_n = st.selectbox(
            "Becado", options=list(nombres.keys()),
            format_func=lambda i: nombres[i], key="nota_becado",
        )
        with st.form("form_nota", clear_on_submit=True):
            periodo = st.text_input("Período (ej. Bimestre 1 - 2027)")
            comentario = st.text_area("Comentario (opcional)")
            foto = st.file_uploader(
                "Foto o PDF de las notas", type=["png", "jpg", "jpeg", "pdf"]
            )
            ok_nota = st.form_submit_button("Guardar notas")

        if ok_nota:
            if not periodo.strip():
                st.error("El período es obligatorio.")
            elif not foto:
                st.error("Sube la foto o el PDF de las notas.")
            else:
                try:
                    ruta = subir_archivo(foto, bid_n, "notas")
                    sb.table("notas").insert({
                        "becado_id": bid_n,
                        "periodo": periodo.strip(),
                        "comentario": comentario.strip() or None,
                        "foto_url": ruta,
                    }).execute()
                    st.success("Notas guardadas.")
                except Exception as e:
                    st.error(f"No se pudo guardar: {e}")

        notas = (
            sb.table("notas")
            .select("periodo, comentario, foto_url, creado_en")
            .eq("becado_id", bid_n).order("creado_en", desc=True).execute().data
        )
        for n in notas:
            with st.expander(f"{n['periodo']}"):
                if n["comentario"]:
                    st.write(n["comentario"])
                if n["foto_url"]:
                    mostrar_archivo(n["foto_url"])

# ---------------- PATROCINADORES ----------------
with tab_pat:
    if "aviso_pat" in st.session_state:
        st.success(st.session_state.pop("aviso_pat"))

    patrocinadores = sb.table("patrocinadores").select("*").order("nombre").execute().data

    st.subheader("Agregar patrocinador")
    with st.form("nuevo_pat", clear_on_submit=True):
        p_nombre = st.text_input("Nombre del patrocinador")
        p_correo = st.text_input("Correo (opcional)")
        ok_pat = st.form_submit_button("Guardar patrocinador")

    if ok_pat:
        if not p_nombre.strip():
            st.error("El nombre es obligatorio.")
        else:
            try:
                sb.table("patrocinadores").insert({
                    "nombre": p_nombre.strip(),
                    "correo": p_correo.strip() or None,
                }).execute()
                st.session_state["aviso_pat"] = f"Se guardó a {p_nombre.strip()}."
                st.rerun()
            except Exception as e:
                st.error(f"No se pudo guardar: {e}")

    if patrocinadores and becados:
        st.subheader("Asignar becado a un patrocinador")
        pat_nombres = {p["id"]: p["nombre"] for p in patrocinadores}
        with st.form("asignar_pat", clear_on_submit=True):
            a_becado = st.selectbox(
                "Becado", options=list(nombres.keys()), format_func=lambda i: nombres[i]
            )
            a_pat = st.selectbox(
                "Patrocinador",
                options=[None] + list(pat_nombres.keys()),
                format_func=lambda i: "Sin patrocinador" if i is None else pat_nombres[i],
            )
            ok_asig = st.form_submit_button("Asignar")
        if ok_asig:
            try:
                sb.table("becados").update({"patrocinador_id": a_pat}).eq(
                    "id", a_becado
                ).execute()
                st.session_state["aviso_pat"] = "Asignación guardada."
                st.rerun()
            except Exception as e:
                st.error(f"No se pudo asignar: {e}")

    if patrocinadores:
        st.subheader("Links de los patrocinadores")
        for p in patrocinadores:
            apoya = [b["nombre"] for b in becados if b.get("patrocinador_id") == p["id"]]
            with st.expander(f"{p['nombre']}  ·  apoya a: {', '.join(apoya) or 'nadie aún'}"):
                st.code(f"{APP_URL}/?t={p['token_acceso']}", language=None)
                st.caption("Quien tenga este link ve solo a los becados de este patrocinador.")

# ---------------- LISTA ----------------
with tab_lista:
    datos = (
        sb.table("becados")
        .select(
            "id, nombre, edad, carrera, establecimiento, estado, "
            "fecha_ingreso, monto_mensual, saldo_inicial"
        )
        .order("nombre").execute().data
    )
    saldos = {
        s["id"]: s["saldo"]
        for s in sb.table("saldo_becados").select("id, saldo").execute().data
    }
    for d in datos:
        d["saldo"] = saldos.get(d.pop("id"), 0)
    if datos:
        st.dataframe(datos, width="stretch")
    else:
        st.info("Aún no hay becados registrados.")