"""Mapa coroplético: compromisos en espacios de diálogo por departamento.

Cuenta las filas del CSV por la columna REGIÓN (no por las coordenadas, que
tienen errores: ver mapa1_puntos.py) y las une a los límites de GADM nivel 1.
Los departamentos sin compromisos van en gris con rayas.

Uso:  python scripts/mapa2_coropleta.py
"""

import unicodedata
from pathlib import Path

import geopandas as gpd
import mapclassify
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch

RAIZ = Path(__file__).resolve().parent.parent
CSV = RAIZ / "datos" / "Compromisos Abiertos en Espacios de Dialogo_Jun2026.csv"
LIMITES = RAIZ / "datos" / "gadm41_PER_1.json"
SALIDA = RAIZ / "mapas" / "mapa2_coropleta.png"

# Cortes de las clases (límite superior de cada una). Los valores van de 2 a 141
# y están muy concentrados abajo, así que se usan cortes fijos y fáciles de leer.
CORTES = [5, 15, 30, 60, 150]
COLORES = ["#FEE8C8", "#FDBB84", "#FC8D59", "#E34A33", "#B30000"]
GRIS = "#D9D9D9"
PROYECCION = "EPSG:32718"  # UTM 18S: deforma menos que lat/lon

# GADM junta las palabras ("LaLibertad"); nombres para mostrar
NOMBRES = {"LaLibertad": "La Libertad", "MadredeDios": "Madre de Dios",
           "SanMartín": "San Martín", "LimaProvince": "Lima Metropolitana",
           "Ancash": "Áncash"}


def clave(texto):
    """'SAN MARTIN' y 'SanMartín' -> 'SANMARTIN'."""
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return sin_tildes.upper().replace(" ", "")


def main():
    df = pd.read_csv(CSV, encoding="latin-1", sep=";", dtype=str)
    conteo = df["REGIÓN"].value_counts().rename("compromisos").to_frame()
    conteo["clave"] = conteo.index.map(clave)

    deps = gpd.read_file(LIMITES)[["NAME_1", "geometry"]]
    deps["clave"] = deps["NAME_1"].map(clave)
    deps["nombre"] = deps["NAME_1"].replace(NOMBRES)
    deps = deps.merge(conteo, on="clave", how="left").to_crs(PROYECCION)

    # Comprobar que todas las regiones del CSV encontraron su polígono
    sin_poligono = set(conteo["clave"]) - set(deps["clave"])
    if sin_poligono:
        raise SystemExit(f"Regiones del CSV sin polígono en GADM: {sin_poligono}")
    assert deps["compromisos"].sum() == len(df), "el total del mapa no coincide con el CSV"

    con_datos = deps[deps["compromisos"].notna()].copy()
    sin_datos = deps[deps["compromisos"].isna()]
    clases = mapclassify.UserDefined(con_datos["compromisos"], bins=CORTES)
    con_datos["clase"] = clases.yb

    fig, ax = plt.subplots(figsize=(8, 10))
    sin_datos.plot(ax=ax, color=GRIS, edgecolor="white", linewidth=0.6, hatch="///")
    con_datos.plot(ax=ax, color=[COLORES[c] for c in con_datos["clase"]],
                   edgecolor="white", linewidth=0.6)

    # Número de compromisos sobre cada departamento con datos
    for _, fila in con_datos.iterrows():
        punto = fila.geometry.representative_point()
        oscuro = fila["clase"] >= 3
        ax.annotate(f"{fila['nombre']}\n{int(fila['compromisos'])}", (punto.x, punto.y),
                    ha="center", va="center", fontsize=7,
                    color="white" if oscuro else "#222222", fontweight="bold")

    # Leyenda
    inicio = [1] + [c + 1 for c in CORTES[:-1]]
    fin = CORTES[:-1] + [int(con_datos["compromisos"].max())]
    elementos = []
    for i, (a, b) in enumerate(zip(inicio, fin)):
        n = int((con_datos["clase"] == i).sum())
        elementos.append(Patch(facecolor=COLORES[i], edgecolor="#999999",
                               label=f"{a} a {b}  ({n} dep.)"))
    elementos.append(Patch(facecolor=GRIS, edgecolor="#999999", hatch="///",
                           label=f"Sin compromisos  ({len(sin_datos)})"))
    ax.legend(handles=elementos, title="Compromisos", loc="lower left",
              fontsize=8, title_fontsize=9, frameon=True)

    ax.set_title("Compromisos en espacios de diálogo por departamento\nPerú, junio de 2026",
                 fontsize=13, fontweight="bold", loc="left")
    ax.set_axis_off()
    fig.text(0.02, 0.02,
             f"Fuente: Plataforma Nacional de Datos Abiertos, «Compromisos abiertos en espacios de "
             f"diálogo» (jun. 2026),\n{len(df)} compromisos contados por la columna REGIÓN. "
             "Límites: GADM 4.1. Elaboración propia.",
             fontsize=7, color="#444444", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.04, 1, 1))

    SALIDA.parent.mkdir(exist_ok=True)
    fig.savefig(SALIDA, dpi=200)
    print(f"{len(df)} compromisos en {len(con_datos)} departamentos; "
          f"{len(sin_datos)} polígonos sin datos: {', '.join(sorted(sin_datos['nombre']))}")
    print(f"Mapa guardado en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
