# mapas-olivar

Mapas de los **compromisos abiertos en espacios de diálogo** del Estado peruano (junio de 2026)
y de la **población por distrito en Ayacucho** (2000-2020), hechos con Python
(geopandas, folium, rasterio, rasterstats).

**Tablero en línea:** https://oscar7br.github.io/mapas-olivar/

## Qué hay en el repositorio

| Archivo | Qué es |
|---|---|
| [`index.html`](index.html) | **Tablero** en un solo archivo: título, cuatro cifras clave, cuatro mapas interactivos (OpenStreetMap de fondo, con zoom) y las fuentes al pie. |
| [`mapas/mapa1_puntos.html`](mapas/mapa1_puntos.html) | **Mapa 1.** Un punto por compromiso (506), con popup de caso, región y tipo de compromiso. El color dice si la coordenada viene tal cual, si se corrigió o si cae en otra región. |
| [`mapas/mapa2_coropleta.png`](mapas/mapa2_coropleta.png) | **Mapa 2.** Compromisos por departamento, contados por la columna REGIÓN; sin datos en gris con rayas. 200 ppp. |
| [`mapas/mapa3_raster.png`](mapas/mapa3_raster.png) | **Mapa 3.** Ayacucho: cambio de población 2000-2020 por distrito (110 distritos) a partir de WorldPop. |
| [`mapas/indicadores.csv`](mapas/indicadores.csv) | Tabla del mapa 3: población 2000 y 2020, cambio porcentual, área y densidad por distrito. |
| `scripts/` | Los programas que generan todo lo anterior (ver abajo). |
| `requirements.txt` | Bibliotecas del entorno de Python. |

### El tablero

Las cuatro cifras clave:

- **506** compromisos abiertos en el CSV.
- **16 de 26** departamentos tienen al menos uno.
- **141 (28 %)** están en Apurímac, el departamento con más.
- **40 de 110** distritos de Ayacucho perdieron población entre 2000 y 2020 (WorldPop).

Los cuatro mapas, uno debajo del otro:

1. Puntos de los compromisos, agrupados cuando están cerca.
2. Mapa de calor de esos mismos puntos.
3. Coropleta por departamento: al pasar el cursor muestra el número de compromisos.
4. Ayacucho, con dos capas que se prenden y se apagan: la grilla de población 2020 (1 km) y el cambio 2000-2020 por distrito.

## Fuentes

Todas se descargaron el **2 de diciembre de 2026** con `scripts/descargar_datos.py`.
La carpeta `datos/` no se sube al repositorio; el script la vuelve a crear.

| Dato | Fuente y dirección |
|---|---|
| Compromisos en espacios de diálogo (CSV, 506 filas) | Plataforma Nacional de Datos Abiertos: https://www.datosabiertos.gob.pe/sites/default/files/Compromisos%20Abiertos%20en%20Espacios%20de%20Dialogo_Jun2026.csv |
| Límites de departamentos (nivel 1) | GADM 4.1: https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PER_1.json.zip |
| Límites de distritos (nivel 3) | GADM 4.1: https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PER_3.json.zip |
| Población 2000, celdas de 1 km | WorldPop: https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2000/PER/per_ppp_2000_1km_Aggregated.tif |
| Población 2020, celdas de 1 km | WorldPop: https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/PER/per_ppp_2020_1km_Aggregated.tif |
| Mapa de fondo del tablero y del mapa 1 | © colaboradores de OpenStreetMap: https://www.openstreetmap.org/copyright |

## Errores encontrados al verificar

**En las coordenadas del CSV de compromisos**

- **29 filas de Puno** tenían la latitud escrita como `?-14.8818`: un carácter extraño delante
  del número, así que no se podían leer como número (IDs 374, 376, 377, 381, 384, 385, 388, 402
  y 411 a 431). Se corrigieron quitando el carácter.
- **13 filas de Loreto** tenían la latitud positiva (`-74.7817, 3.48972`), lo que las ponía en
  Colombia (IDs 13, 20, 24 a 33 y 47). Se corrigieron cambiando el signo.
- **24 puntos caen en otra región** que la que dice la columna REGIÓN: 20 de Ucayali caen en
  Junín (a 8,5 km del límite), 3 de Puno caen en Áncash y 1 de Cusco cae en Arequipa.
  **No se corrigieron**, porque no se sabe cuál es la coordenada correcta; en los mapas van en rojo
  y su popup lo explica.
- Muchos compromisos comparten coordenada: los 506 puntos están en solo **61 lugares distintos**.
  Por eso el mapa 2 (coropleta) cuenta por la columna REGIÓN y no por las coordenadas.

**En los límites de GADM**

- Los nombres vienen con las palabras juntas (`LaLibertad`, `SanMartín`, `MadredeDios`,
  `LosMorochucos`) y `Ancash` sin tilde. Para unirlos con el CSV se compararon sin tildes, sin
  espacios y en mayúsculas, y para mostrarlos se separaron las palabras.
- Se comprobó que las 16 regiones del CSV encontraron su polígono y que el total del mapa
  (506) coincide con el del CSV.

**En la población de WorldPop**

- Son estimaciones **sin ajustar a la ONU**: dan 804 923 habitantes para Ayacucho en 2020,
  bastante más que los ~616 000 del censo del INEI de 2017. Sirven para comparar distritos y ver
  el cambio, no como cifra oficial.
- Control: la suma de los 110 distritos difiere menos de 0,05 % del total del ráster recortado.
- En `indicadores.csv` el cambio de **Pausa** quedó redondeado a `-0.0`: bajó muy poco. En el
  tablero se cuenta como «bajó», igual que en el mapa 3.

## Cómo repetirlo

En Windows, desde esta carpeta y con Python 3.12:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts\probar_entorno.py      # comprueba que todo carga
.venv\Scripts\python scripts\descargar_datos.py     # baja los datos a datos/
.venv\Scripts\python scripts\mapa1_puntos.py        # mapas/mapa1_puntos.html
.venv\Scripts\python scripts\mapa2_coropleta.py     # mapas/mapa2_coropleta.png
.venv\Scripts\python scripts\mapa3_raster.py        # mapas/indicadores.csv y mapa3_raster.png
.venv\Scripts\python scripts\tablero.py             # index.html
```

`mapa3_raster.py` acepta otro departamento: `--departamento Puno`. El tablero usa Ayacucho.
