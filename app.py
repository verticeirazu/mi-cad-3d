import re
import io
import numpy as np
import trimesh
import matplotlib.pyplot as plt
import build123d as bd
import streamlit as st

st.set_page_config(page_title="Vértice Irazú — Compilador CAD 3D", layout="centered")
st.title("⚡ Compilador CAD 3D — Vértice Irazú")

if "nombre_pieza" not in st.session_state:
    st.session_state.nombre_pieza = ""
if "codigo_cad" not in st.session_state:
    st.session_state.codigo_cad = ""

def limpiar_campos():
    st.session_state.nombre_pieza = ""
    st.session_state.codigo_cad = ""

nombre_manual = st.text_input(
    "Nombre de pieza (opcional: si lo dejas vacío lo toma del código @model)",
    key="nombre_pieza"
)

codigo_usuario = st.text_area(
    "Pega aquí tu código Python de build123d:",
    height=250,
    key="codigo_cad"
)

col_compilar, col_limpiar = st.columns([2, 1])
clic_compilar = col_compilar.button("🚀 Compilar y Ver 3D", type="primary", use_container_width=True)
col_limpiar.button("🧹 Limpiar todo", on_click=limpiar_campos, use_container_width=True)

def detectar_nombre_pieza(codigo, manual):
    if manual.strip():
        return re.sub(r'_+', '_', re.sub(r'[^a-zA-Z0-9_-]', '_', manual.strip())).strip('_')
    m_model = re.search(r'@model\s*(?:\([^)]*\))?\s*def\s+([a-zA-Z0-9_]+)\s*\(', codigo)
    if m_model:
        return m_model.group(1)
    m_exp = re.search(r'(?:model\.export|export_step|export_stl)\([^,]+,\s*["\']([^"\'.]+)\.(?:step|stl)["\']', codigo)
    if m_exp and m_exp.group(1).lower() != 'pieza':
        return re.sub(r'[^a-zA-Z0-9_-]', '_', m_exp.group(1))
    m_def = re.search(r'def\s+([a-zA-Z0-9_]+)\s*\(', codigo)
    if m_def and m_def.group(1) != 'model':
        return m_def.group(1)
    return "pieza_vertice"

def preparar_codigo(codigo):
    codigo = re.sub(
        r"^([ \t]*)from\s+(?:cad|text_to_cad)\s+import\s+model.*$",
        r"\1model = lambda f: f",
        codigo,
        flags=re.MULTILINE,
    )
    lineas = [l for l in codigo.splitlines() if not re.search(r'\b(model\.export|export_step|export_stl)\s*\(', l)]
    return "\n".join(lineas)

def renderizar_4_vistas(ruta_stl, titulo):
    malla = trimesh.load(ruta_stl, force="mesh")
    v, f = malla.vertices, malla.faces
    limites = malla.bounds
    dimensiones = malla.extents
    centro = (limites[0] + limites[1]) / 2.0
    radio = np.max(dimensiones) / 1.8

    vistas = [("Isométrica", 25, 45), ("Frontal", 0, -90), ("Lateral", 0, 0), ("Inferior (Z=0)", -85, -90)]
    fig = plt.figure(figsize=(8, 8))
    fig.suptitle(f"Vértice Irazú | Pieza: {titulo}", fontsize=13, fontweight='bold', color='#181C1E')
    for idx, (nom, elev, azim) in enumerate(vistas, 1):
        ax = fig.add_subplot(2, 2, idx, projection='3d')
        ax.plot_trisurf(v[:, 0], v[:, 1], v[:, 2], triangles=f, color='#059669', edgecolor='none', shade=True)
        ax.set_xlim(centro[0] - radio, centro[0] + radio)
        ax.set_ylim(centro[1] - radio, centro[1] + radio)
        ax.set_zlim(centro[2] - radio, centro[2] + radio)
        ax.view_init(elev=elev, azim=azim)
        ax.set_title(nom, fontsize=10, fontweight='bold', color='#181C1E')
        ax.set_axis_off()
    plt.tight_layout(rect=[0, 0, 1, 0.96], pad=0.5)
    buf = io.BytesIO()
    plt.savefig(buf, format='png', dpi=120)
    plt.close(fig)
    return buf.getvalue(), dimensiones, limites[0][2]

if clic_compilar:
    if not codigo_usuario.strip():
        st.error("Pega tu código primero.")
    else:
        nombre_base = detectar_nombre_pieza(codigo_usuario, nombre_manual)
        entorno = {"bd": bd}
        exec("from build123d import *", entorno)
        try:
            exec(preparar_codigo(codigo_usuario), entorno)
            solido = None
            for n in ['result', 'pieza_final', 'pieza', 'modelo', 'cuerpo', 'part']:
                if n in entorno and isinstance(entorno[n], (bd.Shape, bd.BuildPart)):
                    obj = entorno[n]
                    solido = obj.part if isinstance(obj, bd.BuildPart) else obj
                    break
            if solido is None:
                for val in reversed(list(entorno.values())):
                    if isinstance(val, (bd.Shape, bd.BuildPart)):
                        solido = val.part if isinstance(val, bd.BuildPart) else val
                        break
            if solido is None:
                st.error("No se encontró ningún sólido 3D válido.")
            else:
                bd.export_step(solido, "temp.step")
                bd.export_stl(solido, "temp.stl", tolerance=0.02)
                bd.export_stl(solido, "prev.stl", tolerance=0.2)
                png_bytes, dims, z_min = renderizar_4_vistas("prev.stl", nombre_base)

                st.image(png_bytes, use_container_width=True)
                st.info(
                    f"📐 **Dimensiones reales:** `{dims[0]:.2f} mm` (X) × `{dims[1]:.2f} mm` (Y) × `{dims[2]:.2f} mm` (Z)  |  "
                    f"**Base Z min:** `{z_min:.2f} mm`"
                )

                c1, c2, c3 = st.columns(3)
                with open("temp.stl", "rb") as f_stl:
                    c1.download_button("⬇️ STL", f_stl.read(), file_name=f"{nombre_base}.stl", use_container_width=True)
                with open("temp.step", "rb") as f_step:
                    c2.download_button("⬇️ STEP", f_step.read(), file_name=f"{nombre_base}.step", use_container_width=True)
                c3.download_button("⬇️ PNG", png_bytes, file_name=f"{nombre_base}_preview.png", use_container_width=True)
        except Exception as e:
            st.error(f"Error: {type(e).__name__}: {e}")
