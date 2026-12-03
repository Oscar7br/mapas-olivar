"""Descarga los datos del proyecto a datos/ y descomprime los .zip.

Fuentes:
  - Compromisos en espacios de diálogo (Plataforma Nacional de Datos Abiertos)
  - Límites de departamentos y distritos del Perú (GADM 4.1, niveles 1 y 3)
  - Población por km², años 2000 y 2020 (WorldPop)

Los archivos que ya están descargados se saltan, salvo que se use --sobrescribir.
Si una descarga falla, se informa el motivo y se sigue con las demás.

Uso (desde la carpeta del repositorio, con el entorno activado):

    python scripts/descargar_datos.py
"""

import argparse
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests

try:  # certificados de confianza de Windows (necesario en algunas redes)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "datos"

URLS = [
    "https://www.datosabiertos.gob.pe/sites/default/files/Compromisos%20Abiertos%20en%20Espacios%20de%20Dialogo_Jun2026.csv",
    "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PER_1.json.zip",
    "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_PER_3.json.zip",
    "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2000/PER/per_ppp_2000_1km_Aggregated.tif",
    "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/PER/per_ppp_2020_1km_Aggregated.tif",
]
CABECERAS = {"User-Agent": "Mozilla/5.0 (descarga de datos para investigación)"}
INTENTOS = 3


def tamano(bytes_):
    for unidad in ("B", "KB", "MB", "GB"):
        if bytes_ < 1024 or unidad == "GB":
            return f"{bytes_:.1f} {unidad}" if unidad != "B" else f"{bytes_} B"
        bytes_ /= 1024


def descargar(url, destino):
    """Descarga a un archivo .parcial y lo renombra solo si terminó bien."""
    parcial = destino.with_name(destino.name + ".parcial")
    ultimo_error = None
    for intento in range(1, INTENTOS + 1):
        try:
            with requests.get(url, stream=True, headers=CABECERAS, timeout=(15, 60)) as r:
                r.raise_for_status()
                esperado = int(r.headers.get("Content-Length", 0))
                with parcial.open("wb") as f:
                    for bloque in r.iter_content(chunk_size=1 << 20):
                        f.write(bloque)
            recibido = parcial.stat().st_size
            if esperado and recibido != esperado:
                raise IOError(f"descarga incompleta: {recibido} de {esperado} bytes")
            if recibido == 0:
                raise IOError("el servidor devolvió un archivo vacío")
            parcial.replace(destino)
            return
        except (requests.RequestException, IOError) as e:
            ultimo_error = e
            # Errores 4xx (no existe, prohibido): reintentar no sirve
            if isinstance(e, requests.HTTPError) and e.response is not None \
                    and 400 <= e.response.status_code < 500:
                break
            if intento < INTENTOS:
                time.sleep(3 * intento)
    parcial.unlink(missing_ok=True)
    raise ultimo_error


def descomprimir(zip_ruta):
    """Extrae el .zip en datos/, rechazando rutas que salgan de la carpeta."""
    extraidos = []
    with zipfile.ZipFile(zip_ruta) as z:
        for miembro in z.infolist():
            destino = (CARPETA / miembro.filename).resolve()
            if CARPETA.resolve() not in destino.parents:
                raise ValueError(f"ruta sospechosa dentro del zip: {miembro.filename}")
        z.extractall(CARPETA)
        extraidos = [CARPETA / m.filename for m in z.infolist() if not m.is_dir()]
    return extraidos


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sobrescribir", action="store_true")
    args = parser.parse_args()

    CARPETA.mkdir(exist_ok=True)
    resumen, fallos = [], []
    for url in URLS:
        nombre = unquote(Path(urlparse(url).path).name)
        destino = CARPETA / nombre
        try:
            if destino.exists() and not args.sobrescribir:
                estado = "ya estaba"
            else:
                print(f"Descargando {nombre} ...", flush=True)
                inicio = time.time()
                descargar(url, destino)
                estado = f"descargado en {time.time() - inicio:.0f} s"
            resumen.append((nombre, destino.stat().st_size, estado))
            if destino.suffix == ".zip":
                for archivo in descomprimir(destino):
                    resumen.append((f"  └ {archivo.name}", archivo.stat().st_size, "descomprimido"))
        except Exception as e:
            motivo = str(e)
            if isinstance(e, requests.HTTPError) and e.response is not None:
                motivo = f"error HTTP {e.response.status_code} ({e.response.reason})"
            fallos.append((nombre, url, motivo))

    print("\nArchivos en datos/:")
    for nombre, bytes_, estado in resumen:
        print(f"  {nombre:<70} {tamano(bytes_):>10}  ({estado})")
    if fallos:
        print("\nNo se pudieron descargar:")
        for nombre, url, motivo in fallos:
            print(f"  {nombre}\n    {url}\n    motivo: {motivo}")
        sys.exit(1)


if __name__ == "__main__":
    main()
