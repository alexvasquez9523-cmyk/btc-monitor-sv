import csv
import json
import time
import calendar
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


# ==========================================
# BTC INVEST SV - DESCARGADOR HISTORICO
# ==========================================

PRODUCTO = "BTC-USD"
GRANULARIDAD = 300  # 5 minutos
MESES_HISTORICOS = 24

BASE_URL = (
    "https://api.exchange.coinbase.com"
    f"/products/{PRODUCTO}/candles"
)

CARPETA = Path(__file__).resolve().parent / "data"
ARCHIVO_CSV = CARPETA / "BTC_USD_5m_24m.csv"
ARCHIVO_RESUMEN = CARPETA / "resumen_descarga.json"

COLUMNAS = [
    "time",
    "open",
    "high",
    "low",
    "close",
    "volume"
]


def restar_dos_anios(fecha):
    """Resta dos años conservando una fecha válida."""
    nuevo_anio = fecha.year - 2
    nuevo_dia = min(
        fecha.day,
        calendar.monthrange(nuevo_anio, fecha.month)[1]
    )

    return fecha.replace(
        year=nuevo_anio,
        day=nuevo_dia
    )


def convertir_fecha(timestamp):
    return datetime.fromtimestamp(
        timestamp,
        timezone.utc
    ).isoformat(timespec="seconds").replace("+00:00", "Z")


def consultar_bloque(inicio, fin):
    """Consulta un bloque de hasta 300 velas."""

    parametros = urlencode({
        "granularity": GRANULARIDAD,
        "start": convertir_fecha(inicio),
        "end": convertir_fecha(fin)
    })

    url = f"{BASE_URL}?{parametros}"

    for intento in range(6):
        solicitud = Request(
            url,
            headers={
                "User-Agent": "BTC-INVEST-SV/1.0",
                "Accept": "application/json"
            }
        )

        try:
            with urlopen(solicitud, timeout=30) as respuesta:
                datos = json.loads(
                    respuesta.read().decode("utf-8")
                )

                if not isinstance(datos, list):
                    raise ValueError(
                        f"Respuesta inesperada: {datos}"
                    )

                return datos

        except HTTPError as error:
            if error.code == 429 or error.code >= 500:
                espera = min(2 ** intento, 60)
                print(
                    f"HTTP {error.code}. "
                    f"Reintentando en {espera}s..."
                )
                time.sleep(espera)
                continue

            raise

        except (URLError, TimeoutError):
            espera = min(2 ** intento, 60)
            print(f"Error de conexión. Reintento {intento + 1}")
            time.sleep(espera)

    raise RuntimeError(
        f"No se pudo descargar el bloque {inicio}-{fin}"
    )


def descargar_historico():
    CARPETA.mkdir(parents=True, exist_ok=True)

    ahora = datetime.now(timezone.utc)

    # Última vela de cinco minutos ya cerrada.
    fin_fecha = int(ahora.timestamp()) // GRANULARIDAD
    fin_fecha = (fin_fecha - 1) * GRANULARIDAD

    fecha_final = datetime.fromtimestamp(
        fin_fecha,
        timezone.utc
    )

    fecha_inicial = restar_dos_anios(fecha_final)

    inicio_total = (
        int(fecha_inicial.timestamp()) // GRANULARIDAD
    ) * GRANULARIDAD

    # Cada bloque puede contener como máximo 300 marcas
    # de tiempo, contando ambos extremos.
    tamano_bloque = 299 * GRANULARIDAD

    velas = {}
    bloque = 0
    inicio = inicio_total

    print("===================================")
    print("BTC INVEST SV - DESCARGA HISTORICA")
    print("===================================")
    print("Producto:", PRODUCTO)
    print("Intervalo: 5 minutos")
    print("Inicio:", convertir_fecha(inicio_total))
    print("Final:", convertir_fecha(fin_fecha))

    while inicio <= fin_fecha:
        fin = min(
            inicio + tamano_bloque,
            fin_fecha
        )

        bloque += 1

        datos = consultar_bloque(inicio, fin)

        for vela in datos:
            if len(vela) != 6:
                continue

            timestamp = int(vela[0])

            # Coinbase devuelve:
            # [time, low, high, open, close, volume]
            velas[timestamp] = {
                "time": convertir_fecha(timestamp),
                "open": float(vela[3]),
                "high": float(vela[2]),
                "low": float(vela[1]),
                "close": float(vela[4]),
                "volume": float(vela[5])
            }

        print(
            f"Bloque {bloque}: "
            f"{len(datos)} velas recibidas. "
            f"Total único: {len(velas)}"
        )

        inicio = fin + GRANULARIDAD

        # Evitar consultas demasiado rápidas.
        time.sleep(0.25)

    # Orden cronológico.
    velas_ordenadas = [
        velas[t]
        for t in sorted(velas)
    ]

    # Detectar intervalos faltantes.
    esperadas = (
        (fin_fecha - inicio_total) // GRANULARIDAD
    ) + 1

    marcas = set(velas.keys())

    faltantes = [
        timestamp
        for timestamp in range(
            inicio_total,
            fin_fecha + 1,
            GRANULARIDAD
        )
        if timestamp not in marcas
    ]

    # Guardar CSV.
    with ARCHIVO_CSV.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as archivo:

        escritor = csv.DictWriter(
            archivo,
            fieldnames=COLUMNAS
        )

        escritor.writeheader()
        escritor.writerows(velas_ordenadas)

    resumen = {
        "producto": PRODUCTO,
        "granularidad_segundos": GRANULARIDAD,
        "periodo_meses": MESES_HISTORICOS,
        "fecha_inicio_utc": convertir_fecha(inicio_total),
        "fecha_final_utc": convertir_fecha(fin_fecha),
        "velas_esperadas": esperadas,
        "velas_recibidas": len(velas_ordenadas),
        "intervalos_faltantes": len(faltantes),
        "bloques_consultados": bloque,
        "archivo": str(ARCHIVO_CSV.name),
        "estado": (
            "COMPLETO"
            if len(faltantes) == 0
            else "INCOMPLETO"
        )
    }

    with ARCHIVO_RESUMEN.open(
        "w",
        encoding="utf-8"
    ) as archivo:

        json.dump(
            resumen,
            archivo,
            indent=4,
            ensure_ascii=False
        )

    print("\n===================================")
    print("RESULTADO DE LA DESCARGA")
    print("===================================")
    print(json.dumps(
        resumen,
        indent=4,
        ensure_ascii=False
    ))

    if faltantes:
        print(
            "\nADVERTENCIA: existen intervalos faltantes."
        )
        print(
            "No ejecutar el backtesting hasta "
            "revisar los datos."
        )
    else:
        print("\nDESCARGA COMPLETA Y VERIFICADA.")


if __name__ == "__main__":
    descargar_historico()
