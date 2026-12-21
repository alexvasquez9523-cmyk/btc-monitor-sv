import json
import time
import urllib.request
from datetime import datetime, timezone

API = "https://data-api.binance.vision/api/v3/klines"
SALIDA = "analysis_multitemporal.json"

# intervalo, limite, peso_consenso, barras_para_momentum
PERIODOS = {
    "1min": ("1m", 300, 1, 5),
    "5min": ("5m", 300, 2, 5),
    "15min": ("15m", 300, 3, 5),
    "1h": ("1h", 300, 4, 5),
    "4h": ("4h", 300, 5, 5),
    "24h": ("1h", 300, 6, 24),
    "1sem": ("1w", 104, 7, 4),
    "1mes": ("1M", 60, 8, 3),
    "1ano": ("1d", 400, 9, 30)
}

# Antigüedad máxima permitida para participar en el consenso.
# Los límites están expresados en minutos.
MAX_EDAD_MINUTOS = {
    "1min": 5,
    "5min": 20,
    "15min": 60,
    "1h": 240,
    "4h": 960,
    "24h": 240,
    "1sem": 14400,
    "1mes": 64800,
    "1ano": 4320
}


def descargar_velas(intervalo, limite):
    url = (
        f"{API}?symbol=BTCUSDT"
        f"&interval={intervalo}&limit={limite}"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "BTC-Monitor-SV/2.1"}
    )

    with urllib.request.urlopen(req, timeout=25) as r:
        datos = json.load(r)

    ahora = int(time.time() * 1000)
    datos = [v for v in datos if int(v[6]) <= ahora]

    return [{
        "fecha": int(v[0]),
        "apertura": float(v[1]),
        "maximo": float(v[2]),
        "minimo": float(v[3]),
        "cierre": float(v[4]),
        "volumen": float(v[5]),
        "cierre_fecha": int(v[6])
    } for v in datos]



def obtener_precio_actual():
    url = "https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "BTC-Monitor-SV/2.1"}
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        datos = json.load(r)

    return float(datos["price"])


def ema(valores, periodo):
    factor = 2 / (periodo + 1)
    resultado = [valores[0]]

    for valor in valores[1:]:
        resultado.append(
            valor * factor + resultado[-1] * (1 - factor)
        )

    return resultado


def calcular_rsi(precios, periodo=14):
    cambios = [
        precios[i] - precios[i - 1]
        for i in range(1, len(precios))
    ]

    ganancias = [max(x, 0) for x in cambios]
    perdidas = [max(-x, 0) for x in cambios]

    ganancia = sum(ganancias[:periodo]) / periodo
    perdida = sum(perdidas[:periodo]) / periodo

    for i in range(periodo, len(cambios)):
        ganancia = (
            ganancia * (periodo - 1) + ganancias[i]
        ) / periodo

        perdida = (
            perdida * (periodo - 1) + perdidas[i]
        ) / periodo

    if perdida == 0:
        return 100.0 if ganancia > 0 else 50.0

    if ganancia == 0:
        return 0.0

    rs = ganancia / perdida
    return 100 - (100 / (1 + rs))


def limitar(valor, minimo, maximo):
    return max(minimo, min(maximo, valor))


def analizar_periodo(nombre, intervalo, velas, momentum_barras):
    if len(velas) < 50:
        raise ValueError(
            f"Historial insuficiente: {len(velas)} velas; mínimo 50"
        )

    precios = [v["cierre"] for v in velas]
    volumenes = [v["volumen"] for v in velas]

    rapida = ema(precios, 12)
    lenta = ema(precios, 26)

    macd_linea = [
        a - b for a, b in zip(rapida, lenta)
    ]
    senal_macd = ema(macd_linea, 9)

    rsi = calcular_rsi(precios)
    precio = precios[-1]

    ema20 = ema(precios, 20)[-1]
    ema50 = ema(precios, 50)[-1]

    macd = macd_linea[-1]
    macd_senal = senal_macd[-1]
    histograma = macd - macd_senal

    if len(precios) <= momentum_barras:
        raise ValueError("No hay barras suficientes para momentum")

    precio_anterior = precios[-(momentum_barras + 1)]
    momentum = (
        (precio / precio_anterior) - 1
    ) * 100

    volumen_actual = volumenes[-1]
    volumen_medio = sum(volumenes[-21:-1]) / 20

    relacion_volumen = (
        volumen_actual / volumen_medio
        if volumen_medio else 1
    )

    # RSI: los extremos se identifican como advertencia,
    # pero no generan por sí solos una compra o venta.
    if rsi >= 70:
        estado_rsi = "SOBRECOMPRA"
        puntuacion_rsi = 0
    elif rsi <= 30:
        estado_rsi = "SOBREVENTA"
        puntuacion_rsi = 0
    else:
        estado_rsi = "NEUTRAL"
        puntuacion_rsi = limitar(
            (rsi - 50) * 0.4, -8, 8
        )

    puntuacion = 0
    puntuacion += 15 if precio > ema20 else -15
    puntuacion += 15 if ema20 > ema50 else -15
    puntuacion += 25 if histograma > 0 else -25
    puntuacion += puntuacion_rsi
    puntuacion += limitar(momentum * 4, -15, 15)

    if relacion_volumen > 1.2:
        if momentum > 0:
            puntuacion += 10
        elif momentum < 0:
            puntuacion -= 10

    puntuacion = round(
        limitar(puntuacion, -100, 100), 2
    )

    if puntuacion >= 30:
        senal = "COMPRAR"
    elif puntuacion <= -30:
        senal = "VENDER"
    else:
        senal = "NEUTRO"

    ultimas = velas[-20:]

    cierre_utc = datetime.fromtimestamp(
        velas[-1]["cierre_fecha"] / 1000,
        timezone.utc
    )
    ahora_utc = datetime.now(timezone.utc)
    antiguedad_minutos = max(
        0,
        (ahora_utc - cierre_utc).total_seconds() / 60
    )
    limite_antiguedad = MAX_EDAD_MINUTOS[nombre]
    dato_desactualizado = antiguedad_minutos > limite_antiguedad

    return {
        "nombre": nombre,
        "intervalo": intervalo,
        "horizonte_barras_momentum": momentum_barras,
        "precio_usd": round(precio, 2),
        "puntuacion": puntuacion,
        "senal": senal,
        "rsi": round(rsi, 2),
        "estado_rsi": estado_rsi,
        "macd": round(macd, 4),
        "macd_senal": round(macd_senal, 4),
        "ema20": round(ema20, 2),
        "ema50": round(ema50, 2),
        "momentum_pct": round(momentum, 2),
        "volumen_actual": round(volumen_actual, 6),
        "volumen_medio": round(volumen_medio, 6),
        "relacion_volumen": round(relacion_volumen, 2),
        "soporte": round(
            min(v["minimo"] for v in ultimas), 2
        ),
        "resistencia": round(
            max(v["maximo"] for v in ultimas), 2
        ),
        "velas_utilizadas": len(velas),
        "ultima_vela_utc": datetime.fromtimestamp(
            velas[-1]["fecha"] / 1000,
            timezone.utc
        ).isoformat(),
        "cierre_vela_utc": cierre_utc.isoformat(),
        "antiguedad_minutos": round(antiguedad_minutos, 2),
        "limite_antiguedad_minutos": limite_antiguedad,
        "dato_desactualizado": dato_desactualizado
    }


def ejecutar():
    precio_actual = obtener_precio_actual()
    precio_actual_utc = datetime.now(timezone.utc).isoformat()

    print(f"Precio BTC actual Binance: ${precio_actual:,.2f}")

    resultados = {}
    errores = {}

    for nombre, config in PERIODOS.items():
        intervalo, limite_velas, peso, momentum_barras = config

        try:
            velas = descargar_velas(intervalo, limite_velas)

            resultado = analizar_periodo(
                nombre,
                intervalo,
                velas,
                momentum_barras
            )

            resultado["precio_cierre_temporalidad_usd"] = resultado["precio_usd"]
            resultado["precio_actual_usd"] = round(precio_actual, 2)
            resultado["precio_usd"] = round(precio_actual, 2)
            resultado["precio_actual_utc"] = precio_actual_utc

            resultado["peso_consenso"] = peso
            resultados[nombre] = resultado

            print(
                f"{nombre}: {resultado['senal']} "
                f"({resultado['puntuacion']}) "
                f"| RSI {resultado['rsi']} "
                f"({resultado['estado_rsi']}) "
                f"| {resultado['velas_utilizadas']} velas"
            )

        except Exception as error:
            errores[nombre] = str(error)
            print(f"{nombre}: ERROR - {error}")

    if not resultados:
        raise RuntimeError(
            "No se pudo calcular ninguna temporalidad"
        )

    resultados_validos = {
        nombre: r
        for nombre, r in resultados.items()
        if not r["dato_desactualizado"]
    }

    temporalidades_desactualizadas = [
        nombre
        for nombre, r in resultados.items()
        if r["dato_desactualizado"]
    ]

    if not resultados_validos:
        raise RuntimeError(
            "No hay temporalidades con datos suficientemente recientes"
        )

    total_pesos = sum(
        r["peso_consenso"] for r in resultados_validos.values()
    )

    consenso = sum(
        r["puntuacion"] * r["peso_consenso"]
        for r in resultados_validos.values()
    ) / total_pesos

    consenso = round(consenso, 2)

    if consenso >= 30:
        senal_general = "COMPRAR"
    elif consenso <= -30:
        senal_general = "VENDER"
    else:
        senal_general = "NEUTRO"

    resultado_final = {
        "proyecto": "BTC MONITOR SV",
        "activo": "Bitcoin",
        "simbolo": "BTC",
        "fuente_principal": "Binance",
        "precio_actual_usd": round(precio_actual, 2),
        "precio_actual_utc": precio_actual_utc,
        "consenso_puntuacion": consenso,
        "senal_general": senal_general,
        "temporalidades_calculadas": len(resultados),
        "temporalidades_esperadas": len(PERIODOS),
        "temporalidades_validas_consenso": len(resultados_validos),
        "temporalidades_desactualizadas": temporalidades_desactualizadas,
        "resultados": resultados,
        "errores": errores,
        "actualizado_utc": datetime.now(timezone.utc).isoformat(),
        "nota": (
            "Puntuación técnica experimental. No representa "
            "una probabilidad ni garantiza resultados."
        )
    }

    with open(SALIDA, "w", encoding="utf-8") as archivo:
        json.dump(
            resultado_final,
            archivo,
            ensure_ascii=False,
            indent=2
        )

    print("\n===== CONSENSO GENERAL =====")
    print("Señal:", senal_general)
    print("Puntuación:", consenso)
    print(
        "Temporalidades:",
        len(resultados), "/", len(PERIODOS)
    )
    print("Archivo generado:", SALIDA)


if __name__ == "__main__":
    ejecutar()
