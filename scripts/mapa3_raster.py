"""Población por distrito de un departamento a partir de los rásteres de WorldPop.

1. Recorta los rásteres de WorldPop 2000 y 2020 (1 km) al departamento.
2. Suma la población de cada distrito (GADM nivel 3) con estadísticas zonales.
3. Calcula el cambio porcentual 2000-2020 y la densidad (hab/km²).
4. Guarda mapas/indicadores.csv y mapas/mapa3_raster.png (mapa del cambio).

Uso:  python scripts/mapa3_raster.py                 # Ayacucho
      python scripts/mapa3_raster.py --departamento Puno
"""

import argparse
import re
import unicodedata
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
from rasterio.mask import mask
from rasterstats import zonal_stats

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
DEPARTAMENTOS = DATOS / "gadm41_PER_1.json"
DISTRITOS = DATOS / "gadm41_PER_3.json"
RASTERES = {2000: DATOS / "per_ppp_2000_1km_Aggregated.tif",
            2020: DATOS / "per_ppp_2020_1km_Aggregated.tif"}
PROYECCION_AREA = "EPSG:32718"  # UTM 18S, en metros, para calcular áreas


def clave(texto):
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return sin_tildes.upper().replace(" ", "")


def separar(nombre):
    """GADM junta palabras: 'LosMorochucos' -> 'Los Morochucos',
    'SanJosedeTicllas' -> 'San Jose de Ticllas', 'PaucardelSaraSara' -> 'Paucar del Sara Sara'."""
    nombre = re.sub(r"(?<=[a-záéíóúñ])(de|del|la|las|los)(?=[A-ZÁÉÍÓÚÑ])", r" \1 ", nombre)
    return re.sub(r"(?<=[a-záéíóúñ])(?=[A-ZÁÉÍÓÚÑ])", " ", nombre)


def recortar(origen, geometria, destino):
    """Recorta el ráster a la geometría; fuera de ella queda como 'sin dato'."""
    with rasterio.open(origen) as r:
        datos, transform = mask(r, [geometria], crop=True, nodata=r.nodata)
        perfil = r.profile.copy()
    perfil.update(height=datos.shape[1], width=datos.shape[2], transform=transform,
                  compress="deflate")
    with rasterio.open(destino, "w", **perfil) as d:
        d.write(datos)
    valores = np.where(datos[0] == perfil["nodata"], 0, datos[0])
    return float(valores.sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--departamento", default="Ayacucho")
    args = parser.parse_args()

    deps = gpd.read_file(DEPARTAMENTOS)
    dep = deps[deps["NAME_1"].map(clave) == clave(args.departamento)]
    if dep.empty:
        raise SystemExit(f"No existe el departamento '{args.departamento}' en GADM.")
    nombre_dep = dep["NAME_1"].iloc[0]
    slug = clave(nombre_dep).lower()

    dist = gpd.read_file(DISTRITOS)
    dist = dist[dist["NAME_1"] == nombre_dep][["GID_3", "NAME_2", "NAME_3", "geometry"]].copy()

    # 1) Recortar los rásteres al departamento
    carpeta_recortes = DATOS / "recortes"
    carpeta_recortes.mkdir(exist_ok=True)
    recortes, totales_recorte = {}, {}
    for anio, ruta in RASTERES.items():
        recortes[anio] = carpeta_recortes / f"worldpop_{anio}_{slug}.tif"
        totales_recorte[anio] = recortar(ruta, dep.geometry.iloc[0], recortes[anio])

    # 2) Población por distrito (suma de las celdas cuyo centro cae en el distrito)
    for anio, ruta in recortes.items():
        stats = zonal_stats(dist, ruta, stats=["sum", "count"])
        dist[f"pob_{anio}"] = [s["sum"] or 0.0 for s in stats]
        dist[f"celdas_{anio}"] = [s["count"] for s in stats]

    # 3) Indicadores
    dist["area_km2"] = dist.to_crs(PROYECCION_AREA).area / 1e6
    dist["cambio_pct"] = (dist["pob_2020"] / dist["pob_2000"] - 1) * 100
    dist["densidad_2000"] = dist["pob_2000"] / dist["area_km2"]
    dist["densidad_2020"] = dist["pob_2020"] / dist["area_km2"]

    tabla = dist.drop(columns=["geometry", "celdas_2020"]).rename(
        columns={"GID_3": "id_gadm", "NAME_2": "provincia", "NAME_3": "distrito",
                 "celdas_2000": "celdas_1km"})
    tabla.insert(1, "departamento", nombre_dep)
    tabla["provincia"] = tabla["provincia"].map(separar)
    tabla["distrito"] = tabla["distrito"].map(separar)
    tabla = tabla[["id_gadm", "departamento", "provincia", "distrito", "area_km2", "celdas_1km",
                   "pob_2000", "pob_2020", "cambio_pct", "densidad_2000", "densidad_2020"]]
    tabla = tabla.round({"area_km2": 1, "pob_2000": 0, "pob_2020": 0, "cambio_pct": 1,
                         "densidad_2000": 1, "densidad_2020": 1})
    tabla = tabla.sort_values(["provincia", "distrito"])
    (RAIZ / "mapas").mkdir(exist_ok=True)
    tabla.to_csv(RAIZ / "mapas" / "indicadores.csv", index=False, encoding="utf-8-sig")

    # Control: lo sumado por distritos debe parecerse al total del recorte
    for anio in RASTERES:
        suma = dist[f"pob_{anio}"].sum()
        print(f"{anio}: recorte {totales_recorte[anio]:,.0f} hab | suma de distritos "
              f"{suma:,.0f} hab | diferencia {suma / totales_recorte[anio] * 100 - 100:+.2f}%")

    # 4) Mapa del cambio porcentual
    cortes = [-100, -10, 0, 10, 25, 50, 1000]
    etiquetas = ["Bajó más de 10%", "Bajó 0 a 10%", "Subió 0 a 10%", "Subió 10 a 25%",
                 "Subió 25 a 50%", "Subió más de 50%"]
    colores = ["#2166AC", "#92C5DE", "#FDDBC7", "#F4A582", "#D6604D", "#B2182B"]
    mapa = dist.to_crs(PROYECCION_AREA)
    mapa["clase"] = np.digitize(mapa["cambio_pct"], cortes[1:-1])
    fig, ax = plt.subplots(figsize=(10.5, 9))
    mapa.plot(ax=ax, color=[colores[c] for c in mapa["clase"]], edgecolor="white", linewidth=0.4)
    dep.to_crs(PROYECCION_AREA).boundary.plot(ax=ax, color="#333333", linewidth=0.8)
    # Límites de provincia, más marcados
    mapa.dissolve("NAME_2").boundary.plot(ax=ax, color="#666666", linewidth=0.6)

    conteo = mapa["clase"].value_counts()
    leyenda = [Patch(facecolor=colores[i], edgecolor="#999999",
                     label=f"{etiquetas[i]}  ({conteo.get(i, 0)} distritos)")
               for i in range(len(etiquetas))]
    ax.legend(handles=leyenda, title="Cambio de población\n2000-2020", loc="center left",
              bbox_to_anchor=(0.98, 0.5),
              fontsize=8, title_fontsize=9, frameon=True)
    pob00, pob20 = dist["pob_2000"].sum(), dist["pob_2020"].sum()
    miles = lambda x: f"{x:,.0f}".replace(",", " ")
    ax.set_title(f"{nombre_dep}: cambio de población por distrito, 2000-2020\n"
                 f"Total del departamento: {miles(pob00)} → {miles(pob20)} hab "
                 f"({(pob20 / pob00 - 1) * 100:+.1f}%)",
                 fontsize=12, fontweight="bold", loc="left")
    ax.set_axis_off()
    fig.text(0.02, 0.015,
             "Fuente: WorldPop, Global 2000-2020 1 km, estimaciones sin ajustar a la ONU "
             "(per_ppp_2000 y 2020); sobrestiman la población de 2020 respecto del INEI.\n"
             "Límites: GADM 4.1, nivel 3. Población = suma de celdas de 1 km cuyo centro cae "
             "en el distrito. Elaboración propia.",
             fontsize=7, color="#444444", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(RAIZ / "mapas" / "mapa3_raster.png", dpi=200)

    print(f"{len(tabla)} distritos -> mapas/indicadores.csv y mapas/mapa3_raster.png")
    print(f"Rásteres recortados en {carpeta_recortes.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
