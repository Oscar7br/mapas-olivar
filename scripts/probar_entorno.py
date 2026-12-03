"""Comprueba que las bibliotecas del entorno cargan y funcionan.

No solo las importa: con datos inventados reproyecta coordenadas, escribe y lee
un GeoPackage, crea un ráster, calcula estadísticas zonales, clasifica valores
y genera un mapa web y una imagen. Todo en una carpeta temporal que se borra.

Uso:  python scripts/probar_entorno.py
"""

import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # sin ventanas: solo guarda imágenes

import folium
import geopandas as gpd
import mapclassify
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterstats import zonal_stats
from shapely.geometry import box

print("Versiones:")
for nombre, modulo in [("geopandas", gpd), ("folium", folium), ("rasterio", rasterio),
                       ("mapclassify", mapclassify), ("matplotlib", matplotlib)]:
    print(f"  {nombre} {modulo.__version__}")
import rasterstats
print(f"  rasterstats {rasterstats.__version__}")
print(f"  GDAL {rasterio.__gdal_version__} | PROJ {__import__('pyproj').proj_version_str}")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)

    # geopandas: tres cuadrados cerca de Lima, reproyectados a UTM 18S
    zonas = gpd.GeoDataFrame(
        {"zona": ["A", "B", "C"], "valor": [3, 17, 42]},
        geometry=[box(-77.1 + i * 0.05, -12.1, -77.05 + i * 0.05, -12.05) for i in range(3)],
        crs="EPSG:4326",
    )
    utm = zonas.to_crs("EPSG:32718")
    area_km2 = utm.area.sum() / 1e6
    zonas.to_file(tmp / "zonas.gpkg")
    releidas = gpd.read_file(tmp / "zonas.gpkg")
    assert len(releidas) == 3
    print(f"\ngeopandas: reproyección y GeoPackage OK ({area_km2:.1f} km² en total)")

    # rasterio: ráster de 100x100 que cubre las tres zonas
    datos = np.arange(100 * 100, dtype="float32").reshape(100, 100)
    transform = from_origin(-77.1, -12.05, 0.0015, 0.0005)
    with rasterio.open(tmp / "prueba.tif", "w", driver="GTiff", height=100, width=100,
                       count=1, dtype="float32", crs="EPSG:4326", transform=transform) as r:
        r.write(datos, 1)
    with rasterio.open(tmp / "prueba.tif") as r:
        assert r.read(1).shape == (100, 100)
    print("rasterio: escribir y leer GeoTIFF OK")

    # rasterstats: promedio del ráster dentro de cada zona
    stats = zonal_stats(zonas, tmp / "prueba.tif", stats=["mean", "count"], nodata=-999)
    assert all(s["count"] > 0 for s in stats)
    print("rasterstats: estadísticas zonales OK ("
          + ", ".join(f"{z}={s['mean']:.0f}" for z, s in zip(zonas.zona, stats)) + ")")

    # mapclassify: cortes naturales
    cortes = mapclassify.NaturalBreaks(np.array([1, 2, 3, 10, 11, 12, 30, 31, 33]), k=3)
    print(f"mapclassify: Natural Breaks OK (cortes {[float(b) for b in cortes.bins]})")

    # matplotlib: mapa coroplético estático
    ax = zonas.plot(column="valor", scheme="quantiles", k=3, legend=True)
    plt.savefig(tmp / "mapa.png")
    assert (tmp / "mapa.png").stat().st_size > 0
    print("matplotlib: mapa PNG OK")

    # folium: mapa web
    mapa = folium.Map(location=[-12.075, -77.05], zoom_start=12)
    folium.GeoJson(zonas.to_json()).add_to(mapa)
    mapa.save(tmp / "mapa.html")
    assert (tmp / "mapa.html").stat().st_size > 0
    print("folium: mapa HTML OK")

print("\nTodo carga y funciona.")
