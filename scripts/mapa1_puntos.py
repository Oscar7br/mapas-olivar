"""Mapa interactivo de los compromisos en espacios de diálogo: un punto por fila.

Lee datos/Compromisos Abiertos en Espacios de Dialogo_Jun2026.csv (Latin-1,
separado por ';'), limpia las coordenadas, comprueba con GADM que cada punto
caiga en la región que dice el CSV y guarda mapas/mapa1_puntos.html.

Colores de los puntos:
  azul     coordenada tal como viene en el CSV y dentro de su región
  naranja  coordenada corregida (ver CORRECCIONES abajo)
  rojo     el punto cae en otra región distinta a la del CSV (no se corrige)

Uso:  python scripts/mapa1_puntos.py
"""

import html
import unicodedata
from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
from folium.plugins import MarkerCluster

RAIZ = Path(__file__).resolve().parent.parent
CSV = RAIZ / "datos" / "Compromisos Abiertos en Espacios de Dialogo_Jun2026.csv"
REGIONES = RAIZ / "datos" / "gadm41_PER_1.json"
SALIDA = RAIZ / "mapas" / "mapa1_puntos.html"

COLORES = {"ok": "blue", "corregida": "orange", "otra_region": "red"}


def normalizar(texto):
    """'Junín' y 'JUNIN' -> 'JUNIN', para comparar nombres de región."""
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return sin_tildes.upper().replace(" ", "")


def limpiar_coordenadas(df):
    """Devuelve lon, lat numéricas y una nota por fila con lo que se corrigió."""
    notas = pd.Series("", index=df.index)

    lon = pd.to_numeric(df["LONGITUD"].str.strip(), errors="coerce")
    lat_texto = df["LATITUD"].str.strip()

    # 1) Caracteres extraños pegados al número, p. ej. "?-14.8818"
    sucias = lat_texto.str.contains(r"[^0-9.\-]", na=False)
    lat = pd.to_numeric(lat_texto.str.replace(r"[^0-9.\-]", "", regex=True), errors="coerce")
    notas[sucias] = "Latitud corregida: tenía un carácter extraño ('?') antes del número."

    # 2) Latitud positiva: todo el Perú está al sur del ecuador salvo una franja
    #    mínima en Loreto (hasta ~0.04 °S); +3.49 es Colombia: es el signo
    positivas = lat > 0
    lat[positivas] = -lat[positivas]
    notas[positivas] = "Latitud corregida: venía positiva (caía en Colombia); se le cambió el signo."
    return lon, lat, notas


def preparar_puntos():
    """Lee el CSV, limpia coordenadas y marca en qué región cae cada punto.

    Devuelve (GeoDataFrame de puntos con 'estado_coord' y 'nota', filas del CSV).
    """
    df = pd.read_csv(CSV, encoding="latin-1", sep=";", dtype=str)
    filas_csv = len(df)
    lon, lat, notas = limpiar_coordenadas(df)

    validas = lon.notna() & lat.notna()
    puntos = gpd.GeoDataFrame(df[validas].assign(nota=notas[validas]),
                              geometry=gpd.points_from_xy(lon[validas], lat[validas]),
                              crs="EPSG:4326")

    # Comprobar en qué región cae realmente cada punto
    regiones = gpd.read_file(REGIONES)[["NAME_1", "geometry"]]
    puntos = gpd.sjoin(puntos, regiones, how="left", predicate="within").drop(columns="index_right")
    puntos["estado_coord"] = "ok"
    puntos.loc[puntos["nota"] != "", "estado_coord"] = "corregida"
    otra = puntos["REGIÓN"].map(normalizar) != puntos["NAME_1"].map(normalizar)
    puntos.loc[otra, "estado_coord"] = "otra_region"
    puntos.loc[otra, "nota"] = (puntos.loc[otra, "nota"] + " El punto cae en "
                                + puntos.loc[otra, "NAME_1"].fillna("fuera del Perú")
                                + ", no en la región del CSV.").str.strip()
    return puntos, filas_csv


def popup_html(fila):
    """Contenido del popup de un compromiso."""
    contenido = (
        f"<b>Caso:</b> {html.escape(fila['NOMBRE DEL CASO'])}<br>"
        f"<b>Región:</b> {html.escape(fila['REGIÓN'])}<br>"
        f"<b>Tipo de compromiso:</b> {html.escape(str(fila['TIPO DE COMPROMISO']))}"
        f"<br><span style='color:#777'>ID {html.escape(fila['ID'])}</span>"
    )
    if fila["nota"]:
        contenido += f"<br><i style='color:#b45309'>{html.escape(fila['nota'])}</i>"
    return contenido


def main():
    puntos, filas_csv = preparar_puntos()

    # Mapa
    mapa = folium.Map(location=[-9.2, -75.0], zoom_start=5, tiles="OpenStreetMap")
    racimo = MarkerCluster(name="Compromisos").add_to(mapa)
    for _, fila in puntos.iterrows():
        folium.Marker(
            location=[fila.geometry.y, fila.geometry.x],
            popup=folium.Popup(popup_html(fila), max_width=380),
            tooltip=fila["REGIÓN"],
            icon=folium.Icon(color=COLORES[fila["estado_coord"]], icon="info-sign"),
        ).add_to(racimo)

    leyenda = """
    <div style="position:fixed; bottom:24px; left:24px; z-index:9999; background:white;
                padding:10px 14px; border:1px solid #999; border-radius:6px;
                font:13px Arial, sans-serif; line-height:1.6">
      <b>Compromisos en espacios de diálogo (jun. 2026)</b><br>
      <span style="color:#2a81cb">●</span> Coordenada del CSV<br>
      <span style="color:#cb8427">●</span> Coordenada corregida<br>
      <span style="color:#cb2b3e">●</span> Cae en otra región que la del CSV<br>
      <span style="color:#555">Los círculos con número agrupan puntos (su color solo<br>
      indica cuántos son): haz clic para abrirlos.</span>
    </div>"""
    mapa.get_root().html.add_child(folium.Element(leyenda))
    oeste, sur, este, norte = puntos.total_bounds
    mapa.fit_bounds([[sur, oeste], [norte, este]], padding=(30, 30))

    SALIDA.parent.mkdir(exist_ok=True)
    mapa.save(SALIDA)

    print(f"Filas en el CSV: {filas_csv}")
    print(f"Puntos en el mapa: {len(puntos)}  ({puntos.geometry.to_wkt().nunique()} ubicaciones distintas)")
    print(f"Sin coordenadas utilizables: {filas_csv - len(puntos)}")
    print(puntos["estado_coord"].value_counts().rename(
        {"ok": "  tal como vienen", "corregida": "  corregidas",
         "otra_region": "  caen en otra región"}).to_string())
    print(f"Mapa guardado en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
