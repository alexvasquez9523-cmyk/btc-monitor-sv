import json
import time
import math
import statistics
import urllib.request
import urllib.parse
from pathlib import Path
from datetime import datetime, timezone

CARPETA = Path(__file__).resolve().parent / "data"
ARCHIVO_ACTUAL = CARPETA / "proyeccion_24h.json"
ARCHIVO_HISTORIAL = CARPETA / "historial_proyecciones_24h.jsonl"
ARCHIVO_EVALUACIONES = CARPETA / "evaluaciones_24h.jsonl"

INTERVALO = 3600
MIN_HISTORIAL = 120
MAX_DISPERSION_PCT = 0.50
MAX_ANTIGUEDAD_SEGUNDOS = 7200
HORAS_PROYECCION = 24


def utc(ts):
    return datetime.fromtimestamp(
        ts, timezone.utc
    ).isoformat()


def consultar_json(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "BTC-Monitor-SV/1.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as respuesta:
        return json.loads(respuesta.read().decode("utf-8"))


def obtener_binance():
    url = "https://data-api.binance.vision/api/v3/klines?" + (
        urllib.parse.urlencode({
            "symbol": "BTCUSDT",
            "interval": "1h",
            "limit": 200
        })
    )

    datos = consultar_json(url)

    return {
        int(x[0]) // 1000: float(x[4])
        for x in datos
    }


def obtener_coinbase():
    ahora = int(time.time())
    inicio = ahora - 200 * 3600

    url = (
        "https://api.coinbase.com/api/v3/brokerage/"
        "market/products/BTC-USD/candles?"
        + urllib.parse.urlencode({
            "start": inicio,
            "end": ahora,
            "granularity": "ONE_HOUR",
            "limit": 300
        })
    )

    datos = consultar_json(url)

    return {
        int(x["start"]): float(x["close"])
        for x in datos.get("candles", [])
    }


def obtener_kraken():
    url = "https://api.kraken.com/0/public/OHLC?" + (
        urllib.parse.urlencode({
            "pair": "XBTUSD",
            "interval": 60
        })
    )

    datos = consultar_json(url)

    if datos.get("error"):
        raise RuntimeError(str(datos["error"]))

    resultado = datos.get("result", {})
    claves = [k for k in resultado if k != "last"]

    if not claves:
        raise RuntimeError("Kraken no devolvió velas")

    return {
        int(x[0]): float(x[4])
        for x in resultado[claves[0]]
    }


def cargar_fuentes():
    funciones = {
        "BINANCE": obtener_binance,
        "COINBASE": obtener_coinbase,
        "KRAKEN": obtener_kraken
    }

    fuentes = {}
    errores = {}

    for nombre, funcion in funciones.items():
        try:
            fuentes[nombre] = funcion()
            print(nombre, ":", len(fuentes[nombre]), "velas recibidas")
        except Exception as error:
            errores[nombre] = str(error)[:180]
            print(nombre, "ERROR:", str(error)[:150])

    return fuentes, errores


def construir_consenso(fuentes, ahora):
    if len(fuentes) != 3:
        return [], "FALTAN FUENTES"

    comunes = set.intersection(
        *(set(fuentes[nombre]) for nombre in fuentes)
    )

    velas = []

    for ts in sorted(comunes):
        # Solo se utilizan velas completamente cerradas.
        if ts + 3600 > ahora:
            continue

        precios = [
            fuentes[nombre][ts]
            for nombre in ("BINANCE", "COINBASE", "KRAKEN")
        ]

        if any(p <= 0 for p in precios):
            continue

        consenso = statistics.median(precios)

        velas.append({
            "timestamp": ts,
            "precio": consenso,
            "precios": {
                nombre: fuentes[nombre][ts]
                for nombre in fuentes
            }
        })

    if not velas:
        return [], "SIN HORAS COMUNES"

    ultima = velas[-1]
    precios = list(ultima["precios"].values())

    dispersion = (
        (max(precios) - min(precios))
        / statistics.median(precios) * 100
    )

    if dispersion > MAX_DISPERSION_PCT:
        return velas, "FUENTES CON DIFERENCIAS EXCESIVAS"

    antiguedad = ahora - (ultima["timestamp"] + 3600)

    if antiguedad > MAX_ANTIGUEDAD_SEGUNDOS:
        return velas, "HISTORIAL DESACTUALIZADO"

    if len(velas) < MIN_HISTORIAL:
        return velas, "HISTORIAL INSUFICIENTE"

    return velas, "OK"


def crear_filas(velas, estado):
    filas = []

    base_ts = velas[-1]["timestamp"] if velas else None
    precio_base = velas[-1]["precio"] if velas else None

    estimaciones_validas = estado == "OK"

    if estimaciones_validas:
        precios = [x["precio"] for x in velas]
        retornos = [
            math.log(precios[i] / precios[i - 1])
            for i in range(1, len(precios))
            if precios[i] > 0 and precios[i - 1] > 0
        ]

        # Se utilizan las últimas 72 horas para el modelo.
        retornos = retornos[-72:]

        if len(retornos) < 48:
            estimaciones_validas = False
            estado = "HISTORIAL INSUFICIENTE PARA MODELO"
        else:
            media = statistics.mean(retornos)
            volatilidad = statistics.stdev(retornos)

            # Se reduce la influencia de la tendencia reciente.
            deriva = max(-0.001, min(0.001, media * 0.25))
            volatilidad = max(volatilidad, 0.0001)

    for hora in range(1, HORAS_PROYECCION + 1):
        objetivo = (
            base_ts + hora * 3600
            if base_ts is not None else None
        )

        fila = {
            "hora": hora,
            "objetivo_utc": utc(objetivo) if objetivo else None,
            "precio_referencia_observado_usd": (
                round(precio_base, 2)
                if precio_base is not None else None
            ),
            "precio_real_observado_usd": None,
            "precio_estimado_usd": None,
            "rango_estimado_min_usd": None,
            "rango_estimado_max_usd": None,
            "estado": "DATOS INSUFICIENTES"
        }

        if estimaciones_validas:
            central = precio_base * math.exp(deriva * hora)
            amplitud = 1.5 * volatilidad * math.sqrt(hora)

            minimo = central * math.exp(-amplitud)
            maximo = central * math.exp(amplitud)

            fila.update({
                "precio_estimado_usd": round(central, 2),
                "rango_estimado_min_usd": round(minimo, 2),
                "rango_estimado_max_usd": round(maximo, 2),
                "estado": "ESTIMACION EXPERIMENTAL"
            })

        filas.append(fila)

    return filas, estado, base_ts, precio_base


def guardar_json_seguro(ruta, contenido):
    temporal = ruta.with_suffix(ruta.suffix + ".tmp")

    with open(temporal, "w", encoding="utf-8") as archivo:
        json.dump(contenido, archivo, ensure_ascii=False, indent=2)

    temporal.replace(ruta)


def ultima_base_guardada():
    if not ARCHIVO_HISTORIAL.exists():
        return None

    try:
        with open(ARCHIVO_HISTORIAL, encoding="utf-8") as archivo:
            ultima = None
            for linea in archivo:
                if linea.strip():
                    ultima = json.loads(linea)
            return ultima.get("base_timestamp") if ultima else None
    except Exception:
        return None


def registrar_evaluaciones(velas):
    if not ARCHIVO_HISTORIAL.exists():
        return

    reales = {
        x["timestamp"]: x["precio"]
        for x in velas
    }

    evaluados = set()

    if ARCHIVO_EVALUACIONES.exists():
        with open(ARCHIVO_EVALUACIONES, encoding="utf-8") as archivo:
            for linea in archivo:
                try:
                    dato = json.loads(linea)
                    evaluados.add((
                        dato["base_timestamp"],
                        dato["objetivo_timestamp"]
                    ))
                except Exception:
                    continue

    nuevos = []

    with open(ARCHIVO_HISTORIAL, encoding="utf-8") as archivo:
        for linea in archivo:
            try:
                proyeccion = json.loads(linea)
            except Exception:
                continue

            base = proyeccion.get("base_timestamp")

            for fila in proyeccion.get("proyecciones", []):
                if fila.get("precio_estimado_usd") is None:
                    continue

                objetivo = (
                    base + fila["hora"] * 3600
                    if base is not None else None
                )

                clave = (base, objetivo)

                if objetivo not in reales or clave in evaluados:
                    continue

                estimado = fila["precio_estimado_usd"]
                real = reales[objetivo]
                error_pct = (estimado - real) / real * 100

                nuevos.append({
                    "evaluado_utc": utc(time.time()),
                    "base_timestamp": base,
                    "objetivo_timestamp": objetivo,
                    "objetivo_utc": utc(objetivo),
                    "hora_proyectada": fila["hora"],
                    "precio_estimado_usd": estimado,
                    "precio_real_usd": round(real, 2),
                    "error_pct": round(error_pct, 4),
                    "error_absoluto_pct": round(abs(error_pct), 4)
                })

                evaluados.add(clave)

    if nuevos:
        with open(ARCHIVO_EVALUACIONES, "a", encoding="utf-8") as archivo:
            for dato in nuevos:
                archivo.write(json.dumps(dato, ensure_ascii=False) + "\n")

        print("Evaluaciones nuevas:", len(nuevos))


def ejecutar():
    CARPETA.mkdir(parents=True, exist_ok=True)

    ahora = int(time.time())
    fuentes, errores = cargar_fuentes()
    velas, estado = construir_consenso(fuentes, ahora)

    filas, estado, base_ts, precio_base = crear_filas(
        velas, estado
    )

    resultado = {
        "version": "1.0",
        "actualizado_utc": utc(ahora),
        "estado": estado,
        "solo_informativo": True,
        "fuentes_requeridas": ["BINANCE", "COINBASE", "KRAKEN"],
        "fuentes_recibidas": list(fuentes.keys()),
        "errores_fuentes": errores,
        "velas_comunes_cerradas": len(velas),
        "base_timestamp": base_ts,
        "precio_referencia_observado_usd": (
            round(precio_base, 2)
            if precio_base is not None else None
        ),
        "metodo": (
            "Deriva horaria reducida y volatilidad reciente; "
            "rangos orientativos, no probabilidades."
        ),
        "proyecciones": filas
    }

    guardar_json_seguro(ARCHIVO_ACTUAL, resultado)

    if (
        base_ts is not None
        and base_ts != ultima_base_guardada()
    ):
        with open(ARCHIVO_HISTORIAL, "a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(resultado, ensure_ascii=False) + "\n")

    registrar_evaluaciones(velas)

    print("\nPROYECCION BTC 24H")
    print("ESTADO:", estado)
    print("PRECIO BASE:", resultado["precio_referencia_observado_usd"])
    print("HORAS COMUNES:", len(velas))
    print("ARCHIVO:", ARCHIVO_ACTUAL)

    for fila in filas:
        print(
            fila["hora"], "h |",
            fila["precio_estimado_usd"],
            "|", fila["estado"]
        )

    return resultado


if __name__ == "__main__":
    ejecutar()
