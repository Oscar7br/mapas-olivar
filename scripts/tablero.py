"""Tablero en un solo archivo: index.html en la raíz del repositorio.

Arriba un título y cuatro cifras clave; debajo, cuatro mapas de folium (todos
con OpenStreetMap de fondo y zoom), uno bajo otro; al pie, las fuentes.

  1. Puntos de los compromisos (misma limpieza de coordenadas que mapa1_puntos.py)
  2. Mapa de calor de esos mismos puntos
  3. Coropleta de compromisos por departamento, con el dato al pasar el cursor
  4. Ayacucho: grilla de población WorldPop 2020 y cambio 2000-2020 por distrito,
     como dos capas que se prenden y se apagan

Cada mapa va incrustado en un <iframe srcdoc>, así todo queda en un solo archivo.
Necesita haber corrido antes mapa3_raster.py (usa mapas/indicadores.csv y el
ráster recortado de datos/recortes/).

Uso:  python scripts/tablero.py
"""

import html
import sys
from datetime import date
from pathlib import Path

import folium
import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
import rasterio
from folium.plugins import HeatMap, MarkerCluster
from matplotlib.colors import LogNorm
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapa1_puntos as m1          # noqa: E402
import mapa2_coropleta as m2       # noqa: E402
import mapa3_raster as m3          # noqa: E402

RAIZ = m1.RAIZ
SALIDA = RAIZ / "index.html"
DEPARTAMENTO = "Ayacucho"
RASTER_2020 = RAIZ / "datos" / "recortes" / "worldpop_2020_ayacucho.tif"
INDICADORES = RAIZ / "mapas" / "indicadores.csv"

CORTES_CAMBIO = [-10, 0, 10, 25, 50]
ETIQUETAS_CAMBIO = ["Bajó más de 10%", "Bajó 0 a 10%", "Subió 0 a 10%", "Subió 10 a 25%",
                    "Subió 25 a 50%", "Subió más de 50%"]
COLORES_CAMBIO = ["#2166AC", "#92C5DE", "#FDDBC7", "#F4A582", "#D6604D", "#B2182B"]


def miles(x):
    return f"{x:,.0f}".replace(",", " ")


def leyenda(titulo, filas):
    """Cuadro de leyenda dentro del mapa. filas = [(color, texto), ...]."""
    items = "".join(
        f'<div><span style="display:inline-block;width:14px;height:14px;background:{c};'
        f'border:1px solid #999;vertical-align:middle;margin-right:6px"></span>{t}</div>'
        for c, t in filas)
    return folium.Element(
        f'<div style="position:fixed;bottom:22px;left:12px;z-index:9999;background:white;'
        f'padding:8px 12px;border:1px solid #999;border-radius:6px;'
        f'font:12px Arial,sans-serif;line-height:1.7"><b>{titulo}</b>{items}</div>')


def mapa_base(puntos):
    mapa = folium.Map(location=[-9.2, -75.0], zoom_start=5, tiles="OpenStreetMap")
    oeste, sur, este, norte = puntos.total_bounds
    mapa.fit_bounds([[sur, oeste], [norte, este]], padding=(20, 20))
    return mapa


def mapa_puntos(puntos):
    mapa = mapa_base(puntos)
    racimo = MarkerCluster(name="Compromisos").add_to(mapa)
    for _, fila in puntos.iterrows():
        folium.Marker(
            location=[fila.geometry.y, fila.geometry.x],
            popup=folium.Popup(m1.popup_html(fila), max_width=380),
            tooltip=fila["REGIÓN"],
            icon=folium.Icon(color=m1.COLORES[fila["estado_coord"]], icon="info-sign"),
        ).add_to(racimo)
    mapa.get_root().html.add_child(leyenda("Coordenada", [
        ("#2a81cb", "Tal como viene en el CSV"),
        ("#cb8427", "Corregida"),
        ("#cb2b3e", "Cae en otra región que la del CSV")]))
    return mapa


def mapa_calor(puntos):
    mapa = mapa_base(puntos)
    HeatMap([[p.y, p.x] for p in puntos.geometry], radius=18, blur=22, min_opacity=0.35,
            name="Concentración de compromisos").add_to(mapa)
    return mapa


def mapa_coropleta(df):
    conteo = df["REGIÓN"].value_counts().rename("compromisos").to_frame()
    conteo["clave"] = conteo.index.map(m2.clave)
    deps = gpd.read_file(m2.LIMITES)[["NAME_1", "geometry"]]
    deps["clave"] = deps["NAME_1"].map(m2.clave)
    deps["nombre"] = deps["NAME_1"].replace(m2.NOMBRES)
    deps = deps.merge(conteo, on="clave", how="left")
    assert deps["compromisos"].sum() == len(df), "el total del mapa no coincide con el CSV"

    deps["clase"] = deps["compromisos"].apply(
        lambda n: -1 if pd.isna(n) else int(np.searchsorted(m2.CORTES, n)))
    deps["texto"] = deps["compromisos"].apply(
        lambda n: "sin compromisos" if pd.isna(n) else f"{int(n)} compromisos "
                  f"({n / len(df) * 100:.1f}% del total)")
    deps["geometry"] = deps.geometry.simplify(0.01, preserve_topology=True)
    deps = deps[["nombre", "texto", "clase", "geometry"]]

    mapa = folium.Map(location=[-9.2, -75.0], zoom_start=5, tiles="OpenStreetMap")
    folium.GeoJson(
        deps.to_json(), name="Compromisos por departamento",
        style_function=lambda f: {
            "fillColor": m2.GRIS if f["properties"]["clase"] < 0
            else m2.COLORES[f["properties"]["clase"]],
            "color": "white", "weight": 1, "fillOpacity": 0.8},
        highlight_function=lambda f: {"weight": 3, "color": "#333"},
        tooltip=folium.GeoJsonTooltip(["nombre", "texto"], aliases=["", ""],
                                      style="font:13px Arial,sans-serif"),
    ).add_to(mapa)
    oeste, sur, este, norte = deps.total_bounds
    mapa.fit_bounds([[sur, oeste], [norte, este]])

    inicio = [1] + [c + 1 for c in m2.CORTES[:-1]]
    fin = m2.CORTES[:-1] + [int(conteo["compromisos"].max())]
    filas = [(m2.COLORES[i], f"{a} a {b}") for i, (a, b) in enumerate(zip(inicio, fin))]
    filas.append((m2.GRIS, "Sin compromisos"))
    mapa.get_root().html.add_child(leyenda("Compromisos", filas))
    return mapa


def grilla_poblacion(ruta):
    """Reproyecta el ráster a Web Mercator y lo colorea (log) como imagen RGBA."""
    with rasterio.open(ruta) as r:
        transform, ancho, alto = calculate_default_transform(
            r.crs, "EPSG:3857", r.width, r.height, *r.bounds)
        destino = np.full((alto, ancho), np.nan, dtype="float32")
        origen = r.read(1).astype("float32")
        origen[origen == r.nodata] = np.nan
        reproject(origen, destino, src_transform=r.transform, src_crs=r.crs,
                  src_nodata=np.nan, dst_transform=transform, dst_crs="EPSG:3857",
                  dst_nodata=np.nan, resampling=Resampling.nearest)
    izq, abajo = transform * (0, alto)
    der, arriba = transform * (ancho, 0)
    oeste, sur, este, norte = transform_bounds("EPSG:3857", "EPSG:4326", izq, abajo, der, arriba)

    validos = np.isfinite(destino) & (destino > 0.5)
    norma = LogNorm(vmin=1, vmax=float(np.nanpercentile(destino[validos], 99.5)), clip=True)
    rgba = matplotlib.colormaps["YlOrRd"](norma(np.where(validos, destino, 1)))
    rgba[..., 3] = np.where(validos, 0.75, 0)
    return (rgba * 255).astype("uint8"), [[sur, oeste], [norte, este]], norma.vmax


def mapa_region(indicadores):
    dist = gpd.read_file(m3.DISTRITOS)
    dist = dist[dist["NAME_1"] == DEPARTAMENTO][["GID_3", "geometry"]]
    dist = dist.merge(indicadores, left_on="GID_3", right_on="id_gadm")
    dist["clase"] = np.digitize(dist["cambio_pct"], CORTES_CAMBIO)
    # El CSV está redondeado: "-0.0" (Pausa) bajó un poco, va con "Bajó 0 a 10%"
    dist.loc[np.signbit(dist["cambio_pct"]) & (dist["clase"] == 2), "clase"] = 1
    dist["pob00"] = dist["pob_2000"].map(miles)
    dist["pob20"] = dist["pob_2020"].map(miles)
    dist["cambio"] = dist["cambio_pct"].map(lambda x: f"{x:+.1f}%")
    dist["dens"] = dist["densidad_2020"].map(lambda x: f"{x:,.1f} hab/km²".replace(",", " "))
    dist["geometry"] = dist.geometry.simplify(0.002, preserve_topology=True)
    dist = dist[["distrito", "provincia", "pob00", "pob20", "cambio", "dens", "clase",
                 "geometry"]]

    mapa = folium.Map(tiles="OpenStreetMap")
    imagen, limites, maximo = grilla_poblacion(RASTER_2020)
    folium.raster_layers.ImageOverlay(
        imagen, bounds=limites, name="Grilla de población 2020 (WorldPop, 1 km)",
        interactive=False, zindex=2).add_to(mapa)
    folium.GeoJson(
        dist.to_json(), name="Cambio de población por distrito, 2000-2020",
        style_function=lambda f: {"fillColor": COLORES_CAMBIO[f["properties"]["clase"]],
                                  "color": "#555", "weight": 0.6, "fillOpacity": 0.75},
        highlight_function=lambda f: {"weight": 2.5, "color": "#111"},
        tooltip=folium.GeoJsonTooltip(
            ["distrito", "provincia", "pob00", "pob20", "cambio", "dens"],
            aliases=["Distrito", "Provincia", "Población 2000", "Población 2020",
                     "Cambio", "Densidad 2020"], style="font:13px Arial,sans-serif"),
    ).add_to(mapa)
    folium.LayerControl(collapsed=False).add_to(mapa)
    oeste, sur, este, norte = dist.total_bounds
    mapa.fit_bounds([[sur, oeste], [norte, este]])

    conteo = dist["clase"].value_counts()
    filas = [(COLORES_CAMBIO[i], f"{e} ({conteo.get(i, 0)})")
             for i, e in enumerate(ETIQUETAS_CAMBIO)]
    grilla = matplotlib.colormaps["YlOrRd"]
    filas.append((f"linear-gradient(90deg,{matplotlib.colors.to_hex(grilla(0.1))},"
                  f"{matplotlib.colors.to_hex(grilla(0.95))})",
                  f"Grilla: 1 a {miles(maximo)}+ hab/km² (log)"))
    mapa.get_root().html.add_child(leyenda("Cambio 2000-2020 (distritos)", filas))
    return mapa


def incrustar(mapa):
    return (f'<iframe class="mapa" srcdoc="{html.escape(mapa.get_root().render(), quote=True)}"'
            f' loading="lazy"></iframe>')


PLANTILLA = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Compromisos en espacios de diálogo · tablero</title>
<style>
  :root {{ --tinta:#1f2328; --suave:#57606a; --borde:#d0d7de; --fondo:#f6f8fa; --acento:#B30000; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font:15px/1.5 system-ui,-apple-system,"Segoe UI",Arial,sans-serif;
         color:var(--tinta); background:var(--fondo); }}
  main {{ max-width:1100px; margin:0 auto; padding:28px 16px 40px; }}
  h1 {{ font-size:26px; margin:0 0 4px; }}
  .bajada {{ color:var(--suave); margin:0 0 22px; }}
  .cifras {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:28px; }}
  .cifra {{ background:white; border:1px solid var(--borde); border-radius:8px; padding:14px 16px; }}
  .cifra b {{ display:block; font-size:30px; line-height:1.1; color:var(--acento); }}
  .cifra span {{ color:var(--suave); font-size:13px; }}
  section {{ background:white; border:1px solid var(--borde); border-radius:8px;
             padding:16px 16px 12px; margin-bottom:22px; }}
  h2 {{ font-size:18px; margin:0 0 2px; }}
  section p {{ color:var(--suave); margin:0 0 10px; font-size:14px; }}
  .mapa {{ width:100%; height:540px; border:1px solid var(--borde); border-radius:6px; display:block; }}
  footer {{ color:var(--suave); font-size:13px; border-top:1px solid var(--borde); padding-top:14px; }}
  footer li {{ margin-bottom:4px; }}
  a {{ color:#0969da; }}
  @media (max-width:760px) {{ .cifras {{ grid-template-columns:repeat(2,1fr); }}
                              .mapa {{ height:420px; }} }}
</style>
</head>
<body>
<main>
  <h1>Compromisos abiertos en espacios de diálogo · Perú, junio de 2026</h1>
  <p class="bajada">Dónde están los compromisos asumidos por el Estado en mesas de diálogo
  y, en {departamento}, cómo cambió la población entre 2000 y 2020.</p>

  <div class="cifras">
    <div class="cifra"><b>{total}</b><span>compromisos abiertos en el CSV</span></div>
    <div class="cifra"><b>{deps_con} de {deps_total}</b><span>departamentos tienen al menos un compromiso</span></div>
    <div class="cifra"><b>{top_n} ({top_pct}%)</b><span>compromisos en {top_nombre}, el departamento con más</span></div>
    <div class="cifra"><b>{bajan} de {distritos}</b><span>distritos de {departamento} perdieron población, 2000-2020 (WorldPop)</span></div>
  </div>

  <section>
    <h2>1. Cada compromiso en el mapa</h2>
    <p>{puntos} puntos en {ubicaciones} ubicaciones distintas; los números agrupan puntos cercanos:
    haz clic para abrirlos y en cada punto para ver el caso. Naranja: coordenada corregida; rojo:
    cae en otra región que la indicada en el CSV.</p>
    {mapa1}
  </section>

  <section>
    <h2>2. Dónde se concentran</h2>
    <p>Mapa de calor de los mismos {puntos} puntos. Varios compromisos comparten coordenada,
    por eso unos pocos lugares concentran casi todo el color.</p>
    {mapa2}
  </section>

  <section>
    <h2>3. Compromisos por departamento</h2>
    <p>Contados por la columna REGIÓN del CSV. Pasa el cursor sobre un departamento para ver el dato.</p>
    {mapa3}
  </section>

  <section>
    <h2>4. {departamento}: población y cambio por distrito</h2>
    <p>Usa el control de capas (arriba a la derecha) para prender o apagar la grilla de población
    de 2020 y el cambio 2000-2020 por distrito. Pasa el cursor sobre un distrito para ver sus cifras.
    Total del departamento: {pob00} → {pob20} hab ({cambio_dep}).</p>
    {mapa4}
  </section>

  <footer>
    <b>Fuentes</b>
    <ul>
      <li>Compromisos: Plataforma Nacional de Datos Abiertos, «Compromisos Abiertos en Espacios de
        Diálogo» (jun. 2026), <a href="https://www.datosabiertos.gob.pe">datosabiertos.gob.pe</a>.
        Se corrigieron {corregidas} coordenadas (latitud con un «?» delante o con el signo cambiado);
        {otra} puntos caen en otra región que la del CSV y se dejan como vienen.</li>
      <li>Límites de departamentos y distritos: <a href="https://gadm.org">GADM 4.1</a>, niveles 1 y 3.</li>
      <li>Población: <a href="https://www.worldpop.org">WorldPop</a>, Global 2000-2020, 1 km, estimaciones
        sin ajustar a la ONU; sobrestiman la población respecto del INEI. Población por distrito = suma de
        las celdas cuyo centro cae en el distrito.</li>
      <li>Mapa de fondo: © colaboradores de <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>.
        Mapas hechos con folium.</li>
    </ul>
    <p>Elaboración propia · generado el {hoy} con <code>scripts/tablero.py</code>.</p>
  </footer>
</main>
</body>
</html>
"""


def main():
    puntos, filas_csv = m1.preparar_puntos()
    df = pd.read_csv(m1.CSV, encoding="latin-1", sep=";", dtype=str)
    indicadores = pd.read_csv(INDICADORES)
    conteo = df["REGIÓN"].value_counts()
    deps_total = len(gpd.read_file(m2.LIMITES))
    pob00, pob20 = indicadores["pob_2000"].sum(), indicadores["pob_2020"].sum()
    top = m2.NOMBRES.get(conteo.index[0], conteo.index[0].title())

    print("Armando mapas ...", flush=True)
    pagina = PLANTILLA.format(
        departamento=DEPARTAMENTO,
        total=filas_csv,
        deps_con=len(conteo), deps_total=deps_total,
        top_n=conteo.iloc[0], top_pct=round(conteo.iloc[0] / filas_csv * 100),
        top_nombre=top,
        bajan=int(np.signbit(indicadores["cambio_pct"]).sum()), distritos=len(indicadores),
        puntos=len(puntos), ubicaciones=puntos.geometry.to_wkt().nunique(),
        corregidas=int(puntos["nota"].str.startswith("Latitud corregida").sum()),
        otra=int((puntos["estado_coord"] == "otra_region").sum()),
        pob00=miles(pob00), pob20=miles(pob20), cambio_dep=f"{(pob20 / pob00 - 1) * 100:+.1f}%",
        mapa1=incrustar(mapa_puntos(puntos)),
        mapa2=incrustar(mapa_calor(puntos)),
        mapa3=incrustar(mapa_coropleta(df)),
        mapa4=incrustar(mapa_region(indicadores)),
        hoy=date.today().strftime("%d/%m/%Y"),
    )
    SALIDA.write_text(pagina, encoding="utf-8")
    print(f"Tablero guardado en {SALIDA.relative_to(RAIZ)} "
          f"({SALIDA.stat().st_size / 1024 / 1024:.1f} MB)")


if __name__ == "__main__":
    main()
