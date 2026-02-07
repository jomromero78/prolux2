import streamlit as st
import urllib.parse
import streamlit.components.v1 as components
import streamlit_authenticator as stauth
import sqlite3
import pandas as pd
import plotly.express as px
from fpdf import FPDF
from datetime import datetime
import qrcode
import io
from geopy.geocoders import Nominatim
import pandas as pd
import pydeck as pdk

# Así debe quedar tu función (fíjate en el espacio antes de 'conn')
def conectar_db():
    conn = sqlite3.connect('constructor_data6.db', check_same_thread=False)
    return conn

# La función init_db también debe estar bien indentada
def init_db():
    conn = conectar_db()
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS obras 
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                      nombre TEXT UNIQUE, 
                      presupuesto REAL, 
                      avance INTEGER DEFAULT 0, 
                      horas REAL DEFAULT 0,
                      importe_contrato REAL,
                      fecha_contratacion TEXT,
                      jefe_obra TEXT,
                      direccion TEXT)''')
        # Asegúrate de que el nombre sea "recursos" (en minúsculas y plural)
    cursor.execute('''CREATE TABLE IF NOT EXISTS recursos 
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                      obra_id INTEGER, 
                      item TEXT, 
                      cantidad REAL, 
                      precio_u REAL, 
                      subtotal REAL,
                      FOREIGN KEY(obra_id) REFERENCES obras(id))''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS fotos 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, obra_id INTEGER, foto BLOB, fecha TEXT)''')
    conn.commit()
    return conn

conn = init_db()

# --- FUNCIONES DE AYUDA ---
def obtener_obras():
    return pd.read_sql("SELECT * FROM obras", conn)

df_borrar = obtener_obras()

# --- FUNCIÓN CON CACHÉ PARA GEOLOCALIZAR ---
@st.cache_data(show_spinner="Buscando coordenadas...")
def geolocalizar_direccion(direccion):
    try:
        # User_agent debe ser único para evitar bloqueos
        geolocator = Nominatim(user_agent="mi_gestor_obras_v1")
        location = geolocator.geocode(direccion, timeout=10)
        if location:
            return location.latitude, location.longitude
    except Exception:
        return None, None
    return None, None

def crear_pdf(nombre_obra, data_obra, materiales_df):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", "B", 16)
    
    # Usar chr(128) en lugar de "€"
    simbolo_euro = chr(128) 
    
    pdf.cell(200, 10, txt=f"REPORTE: {nombre_obra}", ln=True, align='C')
    pdf.ln(10)
    pdf.set_font("Arial", "", 12)
    
    pdf.cell(200, 10, txt=f"Avance: {data_obra['avance']}% | Horas: {data_obra['horas']}h", ln=True)
    # Cambia el texto del presupuesto aquí:
    pdf.cell(200, 10, txt=f"Presupuesto: {data_obra['presupuesto']} {simbolo_euro}", ln=True)
    y_inicial = pdf.get_y()
    
    pdf.set_font("Arial", "", 11)
    pdf.cell(120, 8, txt=f"Jefe de Obra: {data_obra['jefe_obra']}", ln=True)
    pdf.cell(120, 8, txt=f"Dirección: {data_obra['direccion']}", ln=True)
    pdf.cell(120, 8, txt=f"Fecha Contratación: {data_obra['fecha_contratacion']}")
        # Generar QR de Google Maps si hay dirección
    # --- TABLA DE MATERIALES ---
    pdf.set_xy(10, y_inicial + 50)
    pdf.set_font("Arial", "B", 12)
    pdf.cell(200, 10, txt="Desglose de Materiales y Costes", ln=True)
    # ... resto de tu código de la tabla ...
    # Cuando imprimas el subtotal en el bucle for:
    # pdf.cell(40, 8, f"{row['subtotal']} {simbolo_euro}", 1, ln=True)

    # MUY IMPORTANTE: Asegúrate de que el encode sea 'latin-1'
    return pdf.output(dest='S')
# --- AUTENTICACIÓN ---
config = {
    'credentials': {'usernames': {
        'admin1': {'name': 'José Manuel (Admin)', 'password': '123'},
        'lector1': {'name': 'Invitado', 'password': '456'}
    }},
    'cookie': {'expiry_days': 30, 'key': 'sql_auth_key', 'name': 'obra_cookie'}
}

authenticator = stauth.Authenticate(config['credentials'], config['cookie']['name'], config['cookie']['key'], config['cookie']['expiry_days'])
authenticator.login(location='main')

if st.session_state.get("authentication_status"):
    st.sidebar.write(f"Bienvenido **{st.session_state['name']}**")
    authenticator.logout('Cerrar Sesión', 'sidebar')
    
    rol = "admin" if st.session_state["username"] == 'admin1' else "lector"
    
    if rol == "admin":
        menu = st.sidebar.selectbox("Menú Principal", ["Dashboard", "Añadir Obra", "Ver Obras", "Modificar Obra", "Gestionar Recursos", "Listado General", "Informes PDF"])
    else:
        menu = "Dashboard"

    # --- 1. DASHBOARD (VISTA COMÚN) ---
    if menu == "Dashboard":
        st.title("🏗️ Panel de Control de Obras")
        df_obras = obtener_obras()
        if df_obras.empty:
            st.info("No hay obras registradas.")
        else:
            obra_sel = st.selectbox("Seleccionar Obra", df_obras['nombre'])
            id_obra = df_obras[df_obras['nombre'] == obra_sel]['id'].values[0]
            # --- AQUÍ DEFINIMOS 'data' ---
            # Filtramos el DataFrame para obtener solo la fila de la obra seleccionada
            data = df_obras[df_obras['nombre'] == obra_sel].iloc[0] 
            
            # Consultar materiales de esta obra
            df_mats = pd.read_sql(f"SELECT * FROM recursos WHERE obra_id={id_obra}", conn)
            gasto_total = df_mats['subtotal'].sum()
            
            # Alertas
            porcentaje_presupuesto = (gasto_total / data['presupuesto']) * 100 if data['presupuesto'] > 0 else 0
            if porcentaje_presupuesto > 100: st.error(f"🚨 PRESUPUESTO EXCEDIDO: {porcentaje_presupuesto:.1f}%")
            elif porcentaje_presupuesto > 80: st.warning(f"⚠️ Alerta de Gasto: {porcentaje_presupuesto:.1f}%")

            # Métricas
            c1, c2, c3 = st.columns(3)
            c1.metric("Avance", f"{data['avance']}%")
            c2.metric("Gasto Total", f"{gasto_total:,.2f}€")
            c3.metric("Horas", f"{data['horas']}h")
            
            st.progress(data['avance']/100)
            
            # Gráfico de barras de materiales
            if not df_mats.empty:
                fig = px.bar(df_mats, x="item", y="subtotal", title="Gasto por Material", color="subtotal")
                st.plotly_chart(fig, use_container_width=True)
        # Ficha Técnica Estilo "Tarjeta"
        with st.container(border=True):
            c1, c2, c3 = st.columns(3)
            c1.markdown(f"**📍 Dirección:**\n{data['direccion']}")
            c2.markdown(f"**👤 Jefe de Obra:**\n{data['jefe_obra']}")
            c3.markdown(f"**📅 Fecha Contrato:**\n{data['fecha_contratacion']}")
            
            st.divider()
            
            m1, m2, m3 = st.columns(3)
            m1.metric("Importe Contrato", f"{data['importe_contrato']:,.2f} €")
            m2.metric("Facturado", f"{data['presupuesto']:,.2f} €")
            # Margen calculado: Contrato - Presupuesto Interno
            margen = data['importe_contrato'] - data['presupuesto']
            m3.metric("Margen Previsto", f"{margen:,.2f} €", delta_color="normal")
    # --- 2. AÑADIR OBRA (ADMIN) ---

    elif menu == "Añadir Obra":
        st.header("📋 Registro de Nuevo Contrato")
        with st.form("nueva_obra_completa"):
            nombre = st.text_input("Nombre de la Obra")
            direccion = st.text_input("Dirección de la Obra")
            col1, col2 = st.columns(2)
            importe = col1.number_input("Importe de Contrato (€)", min_value=0.0)
            presu_int = col2.number_input("Facturado (€)", min_value=0.0)
            col3, col4 = st.columns(2)
            fecha_cont = col3.date_input("Fecha de Contratación")
            jefe = col4.text_input("Jefe de Obra")
            
            if st.form_submit_button("Dar de Alta Proyecto"):
                try:
                    conn.execute('''INSERT INTO obras 
                        (nombre, presupuesto, importe_contrato, fecha_contratacion, jefe_obra, direccion) 
                        VALUES (?, ?, ?, ?, ?, ?)''', 
                        (nombre, presu_int, importe, str(fecha_cont), jefe, direccion))
                    conn.commit()
                    st.success("✅ Obra y Contrato registrados correctamente")
                except: st.error("Error: El nombre de la obra ya existe.")
   
    elif menu == "Modificar Obra":
        st.header("📝 Editar Información de Proyecto")
        
        df_obras = obtener_obras()
        if df_obras.empty:
            st.warning("No hay obras para editar.")
        else:
            obra_sel = st.selectbox("Seleccione la obra a modificar:", df_obras['nombre'])
            # Extraer datos actuales
            data = df_obras[df_obras['nombre'] == obra_sel].iloc[0]
            id_obra = int(data['id'])

            with st.form("form_edicion"):
                st.subheader(f"Editando: {data['nombre']}")
                
                # Campos precargados con la info actual
                nuevo_nombre = st.text_input("Nombre de la Obra", value=data['nombre'])
                nueva_dir = st.text_input("Dirección", value=data['direccion'])
                
                col1, col2 = st.columns(2)
                nuevo_presu = col1.number_input("Facturado (€)", value=float(data['presupuesto']))
                nuevo_imp = col2.number_input("Importe Contrato (€)", value=float(data['importe_contrato']))
                
                col3, col4 = st.columns(2)
                nuevo_jefe = col3.text_input("Jefe de Obra", value=data['jefe_obra'])
                # Convertir fecha de texto a objeto date para el widget
                fecha_actual = datetime.strptime(data['fecha_contratacion'], '%Y-%m-%d') if data['fecha_contratacion'] else datetime.now()
                nueva_fecha = col4.date_input("Fecha Contratación", value=fecha_actual)

                if st.form_submit_button("Actualizar Datos"):
                    try:
                        conn.execute('''UPDATE obras SET 
                                        nombre=?, presupuesto=?, importe_contrato=?, 
                                        fecha_contratacion=?, jefe_obra=?, direccion=? 
                                        WHERE id=?''', 
                                     (nuevo_nombre, nuevo_presu, nuevo_imp, str(nueva_fecha), nuevo_jefe, nueva_dir, id_obra))
                        conn.commit()
                        st.success("✅ Cambios guardados correctamente")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error al actualizar: {e}")
    elif menu == "Ver Obras":
        st.title("🧐 Consulta Detallada")
        
        df_obras = obtener_obras()
        if df_obras.empty:
            st.warning("No hay obras registradas.")
        else:
            obra_sel = st.selectbox("Seleccione Proyecto:", df_obras['nombre'])
            data = df_obras[df_obras['nombre'] == obra_sel]
            if not data.empty:
                # .iloc[0] (con el cero entre corchetes) extrae la primera fila como un objeto Serie
                data = data.iloc[0] 
            else:
                st.error("No se encontró la información de la obra seleccionada.")
                st.stop()
            # --- FORMA CORRECTA Y SEGURA ---

            # --- DISEÑO EN COLUMNAS (DATOS IZQ | MAPA DER) ---
            col_datos, col_mapa = st.columns([1, 1], gap="large")
            
            with col_datos:
                st.subheader("📋 Información General")
                with st.container(border=True):
                    st.markdown(f"**📍 Dirección:**\n{data['direccion']}")
                    st.markdown(f"**👤 Jefe de Obra:**\n{data['jefe_obra']}")
                    st.markdown(f"**📅 Fecha Contrato:**\n{data['fecha_contratacion']}")
                    st.divider()
                    st.metric("Importe Contrato", f"{data['importe_contrato']:,.2f} €")
                    st.metric("Facturado", f"{data['presupuesto']:,.2f} €")

            with col_mapa:
                st.subheader("📍 Mapa de Red de Proyectos")

                if data['direccion']:
                    # 1. Obtener coordenadas de TODAS las obras
                    todas_las_obras = obtener_obras()
                    puntos_lista = []

                    for _, fila in todas_las_obras.iterrows():
                        if fila['direccion']:
                            lat_f, lon_f = geolocalizar_direccion(fila['direccion'])
                            if lat_f and lon_f:
                                # Si es la obra que estamos consultando, color ROJO, sino AZUL
                                color = "#FF0000" if fila['nombre'] == obra_sel else "#0000FF"
                                puntos_lista.append({
                                    'lat': lat_f, 
                                    'lon': lon_f, 
                                    'color': color,
                                    'nombre': fila['nombre']
                                })

                    if puntos_lista:
                        df_mapa = pd.DataFrame(puntos_lista)
                        
                        # Renderizar mapa con colores diferenciados
                        st.map(df_mapa, 
                            latitude='lat', 
                            longitude='lon', 
                            color='color', 
                            zoom=12)
                        
                        st.caption("🔴 Obra actual | 🔵 Otras obras en curso")
                    else:
                        st.error("No se pudieron obtener coordenadas para el mapa.")
                else:
                    st.info("Falta dirección para mostrar el mapa.")

            # --- PARTE INFERIOR: RECURSOS Y FOTOS ---
            st.divider()
            t1, t2 = st.tabs(["📦 Materiales y Costes", "📸 Galería Fotográfica"])
            
            with t1:
                df_mats = pd.read_sql(f"SELECT item, cantidad, precio_u, subtotal FROM recursos WHERE obra_id={data['id']}", conn)
                st.dataframe(df_mats, use_container_width=True, hide_index=True)
            
            with t2:
                fotos_df = pd.read_sql(f"SELECT foto, fecha FROM fotos WHERE obra_id={data['id']} ORDER BY id DESC", conn)
                if not fotos_df.empty:
                    c_fotos = st.columns(3)
                    for i, r in fotos_df.iterrows():
                        c_fotos[i % 3].image(r['foto'], caption=r['fecha'], use_container_width=True)

    elif menu == "Gestionar Recursos":
        st.header("📊 Gestión de Costes y Mano de Obra")
        
        # 1. Selección de Obra
        df_obras = obtener_obras() # Función que ya creamos para SQL
        if df_obras.empty:
            st.warning("No hay obras registradas. Crea una primero.")
        else:
            obra_sel = st.selectbox("Seleccionar Obra para actualizar", df_obras['nombre'])
            data = df_obras[df_obras['nombre'] == obra_sel].iloc[0]
            id_obra = int(data['id'])

            # --- MONITOR DE PRESUPUESTO EN TIEMPO REAL ---
            # Sumamos el gasto de la tabla 'recursos' para esta obra
            df_gastos = pd.read_sql(f"SELECT SUM(subtotal) as total FROM recursos WHERE obra_id={id_obra}", conn)
            gasto_acumulado = df_gastos['total'].iloc[0] if df_gastos['total'].iloc[0] else 0.0
            
            presu_max = data['presupuesto']
            if presu_max > 0:
                porcentaje = (gasto_acumulado / presu_max) * 100
                st.write(f"**Gasto Actual:** {gasto_acumulado:,.2f}€ / {presu_max:,.2f}€")
                
                if porcentaje >= 100:
                    st.error(f"🚨 PRESUPUESTO EXCEDIDO ({porcentaje:.1f}%)")
                elif porcentaje >= 80:
                    st.warning(f"⚠️ Alerta: Has consumido el {porcentaje:.1f}%")
                else:
                    st.success(f"✅ Presupuesto disponible: {100 - porcentaje:.1f}%")
                st.progress(min(porcentaje / 100, 1.0))

            st.divider()

            # --- PESTAÑAS DE ACCIÓN ---
            tab_mat, tab_hrs, tab_av = st.tabs(["📦 Materiales", "⏱️ Horas", "📈 Avance %"])

            with tab_mat:
                st.subheader("Añadir Material")
                with st.form("form_material", clear_on_submit=True):
                    nom_m = st.text_input("Descripción del material")
                    c1, c2 = st.columns(2)
                    cant_m = c1.number_input("Cantidad", min_value=0.1, step=1.0)
                    pre_m = c2.number_input("Precio Unitario (€)", min_value=0.0, step=0.1)
                    
                    if st.form_submit_button("Registrar Material"):
                        sub = cant_m * pre_m
                        conn.execute("INSERT INTO recursos (obra_id, item, cantidad, precio_u, subtotal) VALUES (?,?,?,?,?)",
                                     (id_obra, nom_m, cant_m, pre_m, sub))
                        conn.commit()
                        st.success(f"Añadido {nom_m} por {sub}€")
                        st.rerun()

            with tab_hrs:
                st.subheader("Imputar Horas de Trabajo")
                h_nuevas = st.number_input("Añadir horas nuevas", min_value=0.5, step=0.5)
                if st.button("Actualizar Horas Totales"):
                    conn.execute("UPDATE obras SET horas = horas + ? WHERE id = ?", (h_nuevas, id_obra))
                    conn.commit()
                    st.success(f"Se han añadido {h_nuevas}h a la obra")
                    st.rerun()

            with tab_av:
                st.subheader("Progreso de la Obra")
                nuevo_av = st.slider("Ajustar avance (%)", 0, 100, int(data['avance']))
                if st.button("Guardar Avance"):
                    conn.execute("UPDATE obras SET avance = ? WHERE id = ?", (nuevo_av, id_obra))
                    conn.commit()
                    st.toast("Avance actualizado", icon="✅")
                    st.rerun()
    
    elif menu == "Listado General":
        st.title("📋 Listado Global de Obras")
        
        # 1. Obtener datos combinando Obras y el sumatorio de sus Gastos
        query = """
            SELECT 
                o.nombre AS 'Obra',
                o.jefe_obra AS 'Jefe de Obra',
                o.importe_contrato AS 'Importe (€)',
                o.presupuesto AS 'Facturado(€)',
                o.avance AS '% Avance',
                o.horas AS 'Horas Totales',
                IFNULL(SUM(r.subtotal), 0) AS 'Gasto Materiales (€)'
            FROM obras o
            LEFT JOIN recursos r ON o.id = r.obra_id
            GROUP BY o.id
        """
        df_listado = pd.read_sql(query, conn)

        if df_listado.empty:
            st.warning("No hay obras registradas para mostrar.")
        else:
            # 2. Métricas Globales del Negocio
            total_contratado = df_listado['Importe (€)'].sum()
            total_gastado = df_listado['Gasto Materiales (€)'].sum()
            
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Contratado", f"{total_contratado:,.2f} €")
            c2.metric("Inversión Materiales", f"{total_gastado:,.2f} €")
            c3.metric("Obras Activas", len(df_listado))
            
            st.divider()

            # 3. Tabla Interactiva con Estilo
            st.subheader("Detalle de Proyectos")
            # --- FUNCIÓN PARA RESALTAR EXCESOS ---
            def resaltar_excesos(fila):
                # Comparamos Gasto vs Presupuesto Interno
                if fila['Gasto Materiales (€)'] > fila['Facturado(€)']:
                    return ['background-color: #ffcccc'] * len(fila) # Rojo suave para la fila
                return [''] * len(fila)

            # --- VISUALIZACIÓN EN EL MENÚ ---
            if not df_listado.empty:
                st.subheader("Detalle de Proyectos")
                st.info("💡 Las filas en rojo indican obras que han superado su contrato.")
                
                # Aplicamos el estilo condicional y el formato de moneda
                df_estilado = df_listado.style.apply(resaltar_excesos, axis=1).format({
                    'Importe (€)': '{:,.2f} €',
                    'Facturado (€)': '{:,.2f} €',
                    'Gasto Materiales (€)': '{:,.2f} €',
                    '% Avance': '{} %'
                })

                st.dataframe(
                    df_estilado,
                    use_container_width=True,
                    hide_index=True
                )
            # 4. Botón de Exportación a CSV (Excel)
            csv = df_listado.to_csv(index=False).encode('utf-8')
            st.download_button(
                label="📥 Descargar Listado (Excel/CSV)",
                data=csv,
                file_name=f"listado_obras_{datetime.now().strftime('%Y%m%d')}.csv",
                mime='text/csv',
            )

    # --- 4. INFORMES PDF (ADMIN) ---
    elif menu == "Informes PDF":
        st.header("Generar Reportes")
        df_obras = obtener_obras()
        obra_sel = st.selectbox("Obra para informe", df_obras['nombre'])
        id_obra = df_obras[df_obras['nombre'] == obra_sel]['id'].values[0]
        
        data_obra = df_obras[df_obras['id'] == id_obra].iloc[0]
        df_mats = pd.read_sql(f"SELECT * FROM recursos WHERE obra_id={id_obra}", conn)
        
        pdf_bytes = crear_pdf(obra_sel, data_obra, df_mats)
        st.download_button("Descargar PDF", pdf_bytes, f"Informe_{obra_sel}.pdf", "application/pdf")

# --- BLOQUE DE ELIMINACIÓN (CORREGIDO) ---
        st.divider()
        st.subheader("🗑️ Zona de Peligro: Eliminar Obra")
        
        df_borrar = obtener_obras()
        if not df_borrar.empty:
            obra_a_borrar = st.selectbox("Seleccionar obra para eliminar", df_borrar['nombre'], key="del_box")
            confirmar = st.checkbox(f"Confirmo que deseo borrar '{obra_a_borrar}'")
            
            if st.button("Eliminar Obra Definitivamente", type="primary", disabled=not confirmar):
                id_obra = int(df_borrar[df_borrar['nombre'] == obra_a_borrar]['id'].iloc[0])
                conn.execute("DELETE FROM recursos WHERE obra_id = ?", (id_obra,))
                conn.execute("DELETE FROM fotos WHERE obra_id = ?", (id_obra,))
                conn.execute("DELETE FROM obras WHERE id = ?", (id_obra,))
                conn.commit()
                st.success("Obra eliminada")
                st.rerun()

elif st.session_state.get("authentication_status") is False:
    st.error('Usuario o contraseña incorrectos')
