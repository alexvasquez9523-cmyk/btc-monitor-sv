import csv
import json
import time
import calendar
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


PRODUCTO = "BTC-USD"
GRANULARIDAD = 300
MESES = 24
MAX_VELAS = 300

BASE = Path(__file__).resolve().parent
CARPETA = BASE / "data"

CSV_FILE = CARPETA / "BTC_USD_5m_24m.csv"
RESUMEN_FILE = CARPETA / "resumen_descarga.json"

URL = (
    f"https://api.exchange.coinbase.com/"
    f"products/{PRODUCTO}/candles"
)


def fecha_iso(timestamp):
    return datetime.fromtimestamp(
        timestamp,
        timezone.utc
    ).isoformat(timespec="seconds").replace("+00:00", "Z")


def restar_meses(fecha, meses):
    total = fecha.year * 12 + fecha.month - 1 - meses
    anio, mes = divmod(total, 12)
    mes += 1

    dia = min(
        fecha.day,
        calendar.monthrange(anio, mes)[1]
    )

    return fecha.replace(
        year=anio,
        month=mes,
        day=dia
    )


def consultar(inicio, fin):
    parametros = urlencode({
        "granularity": GRANULARIDAD,
        "start": fecha_iso(inicio),
        "end": fecha_iso(fin)
    })

    solicitud = Request(
        f"{URL}?{parametros}",
        headers={
            "User-Agent": "BTC-INVEST-SV/1.0",
            "Accept": "application/json"
        }
    )

    for intento in range(6):
        try:
            with urlopen(solicitud, timeout=30) as respuesta:
                datos = json.loads(
                    respuesta.read().decode("utf-8")
                )

            if not isinstance(datos, list):
                raise ValueError(
                    "Respuesta inesperada de Coinbase"
                )

            if len(datos) > MAX_VELAS:
                raise ValueError(
                    "Coinbase devolvió más de 300 velas"
                )

            return datos

        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504):
                raise

            espera = min(2 ** intento, 60)
            print(f"HTTP {error.code}; espera {espera}s")
            time.sleep(espera)

        except (URLError, TimeoutError):
            espera = min(2 ** intento, 60)
            print(f"Error de conexión; espera {espera}s")
            time.sleep(espera)

    raise RuntimeError(
        f"No se pudo recuperar {fecha_iso(inicio)}"
    )


def descargar():
    CARPETA.mkdir(parents=True, exist_ok=True)

    ahora = datetime.now(timezone.utc)

    fin = int(ahora.timestamp()) // GRANULARIDAD
    fin = (fin - 1) * GRANULARIDAD

    fecha_final = datetime.fromtimestamp(
        fin,
        timezone.utc
    )

    fecha_inicio = restar_meses(fecha_final, MESES)

    inicio_total = (
        int(fecha_inicio.timestamp()) // GRANULARIDAD
    ) * GRANULARIDAD

    paso = (MAX_VELAS - 1) * GRANULARIDAD

    velas = {}
    bloques = 0
    errores = []

    inicio = inicio_total

    while inicio <= fin:
        final_bloque = min(inicio + paso, fin)
        bloques += 1

        print(
            f"Descargando bloque {bloques}: "
            f"{fecha_iso(inicio)}"
        )

        try:
            datos = consultar(inicio, final_bloque)

            for fila in datos:
                if len(fila) != 6:
                    continue

                timestamp = int(fila[0])

                if not (inicio <= timestamp <= final_bloque):
                    continue

                vela = {
                    "time": fecha_iso(timestamp),
                    "open": float(fila[3]),
                    "high": float(fila[2]),
                    "low": float(fila[1]),
                    "close": float(fila[4]),
                    "volume": float(fila[5])
                }

                if (
                    vela["low"] > vela["high"]
                    or vela["low"] > vela["open"]
                    or vela["low"] > vela["close"]
                    or vela["high"] < vela["open"]
                    or vela["high"] < vela["close"]
                    or vela["volume"] < 0
                ):
                    raise ValueError(
                        f"Vela inválida: {timestamp}"
                    )

                velas[timestamp] = vela

        except Exception as error:
            errores.append({
                "inicio": fecha_iso(inicio),
                "final": fecha_iso(final_bloque),
                "error": str(error)
            })

        inicio = final_bloque + GRANULARIDAD
        time.sleep(0.35)

    ordenadas = [
        velas[t]
        for t in sorted(velas)
    ]

    esperadas = (
        (fin - inicio_total) // GRANULARIDAD
    ) + 1

    recibidas = len(ordenadas)
    faltantes = max(0, esperadas - recibidas)

    timestamps = sorted(velas)

    huecos = []

    for anterior, siguiente in zip(
        timestamps,
        timestamps[1:]
    ):
        diferencia = siguiente - anterior

        if diferencia > GRANULARIDAD:
            huecos.append({
                "desde": fecha_iso(anterior),
                "hasta": fecha_iso(siguiente),
                "intervalos_sin_vela": (
                    diferencia // GRANULARIDAD
                ) - 1
            })

    with CSV_FILE.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as archivo:

        escritor = csv.DictWriter(
            archivo,
            fieldnames=[
                "time",
                "open",
                "high",
                "low",
                "close",
                "volume"
            ]
        )

        escritor.writeheader()
        escritor.writerows(ordenadas)

    resumen = {
        "producto": PRODUCTO,
        "intervalo_segundos": GRANULARIDAD,
        "meses_solicitados": MESES,
        "inicio_utc": fecha_iso(inicio_total),
        "final_utc": fecha_iso(fin),
        "bloques_consultados": bloques,
        "velas_recibidas": recibidas,
        "velas_teoricas": esperadas,
        "intervalos_sin_vela": faltantes,
        "huecos_detectados": huecos,
        "errores_bloques": errores,
        "estado": (
            "ERROR"
            if errores or recibidas == 0
            else "REVISAR_INTERVALOS"
        )
    }

    with RESUMEN_FILE.open(
        "w",
        encoding="utf-8"
    ) as archivo:

        json.dump(
            resumen,
            archivo,
            indent=4,
            ensure_ascii=False
        )

    print("\nRESUMEN DE DESCARGA")
    print(json.dumps(
        resumen,
        indent=4,
        ensure_ascii=False
    ))

    if errores:
        raise RuntimeError(
            "Descarga incompleta. "
            "Revisar resumen_descarga.json"
        )


if __name__ == "__main__":
    descargar()
