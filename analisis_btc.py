import json
import urllib.request
from datetime import datetime, timezone

BINANCE_URL = "https://api.binance.com/api/v3/klines"
COINGECKO_URL = "https://api.coingecko.com/api/v3"


def solicitar_json(url, timeout=20):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "BTC-Monitor-SV/1.0"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as respuesta:
        return json.load(respuesta)


def obtener_datos_binance():
    url = BINANCE_URL + "?symbol=BTCUSDT&interval=1h&limit=200"
    velas = solicitar_json(url)

    if len(velas) < 36:
        raise ValueError("Binance devolvió pocas velas")

    # Se excluye la última vela, que puede estar todavía abierta.
    velas = velas[:-1]

    precios = [float(v[4]) for v in velas]
    volumenes = [float(v[7]) for v in velas]

    return {
        "prices": [[0, p] for p in precios],
        "total_volumes": [[0, v] for v in volumenes],
        "fuente": "Binance"
    }


def obtener_datos_coingecko():
    url = (
        COINGECKO_URL
        + "/coins/bitcoin/market_chart"
        + "?vs_currency=usd&days=7&interval=hourly"
    )
    datos = solicitar_json(url)

    if len(datos.get("prices", [])) < 35:
        raise ValueError("CoinGecko devolvió datos insuficientes")

    datos["fuente"] = "CoinGecko (respaldo)"
    return datos


def obtener_datos():
    try:
        datos = obtener_datos_binance()
        print("FUENTE DE DATOS: BINANCE", flush=True)
        return datos
    except Exception as error_binance:
        print("BINANCE NO DISPONIBLE:", repr(error_binance), flush=True)

    try:
        datos = obtener_datos_coingecko()
        print("FUENTE DE DATOS: COINGECKO (RESPALDO)", flush=True)
        return datos
    except Exception as error_coingecko:
        raise RuntimeError(
            "Ambas fuentes fallaron. "
            f"Binance: {error_binance!r}. "
            f"CoinGecko: {error_coingecko!r}"
        )


def ema(valores, periodo):
    resultado = []
    factor = 2 / (periodo + 1)

    for i, valor in enumerate(valores):
        if i == 0:
            resultado.append(valor)
        else:
            resultado.append(
                valor * factor + resultado[-1] * (1 - factor)
            )

    return resultado


def calcular_rsi(precios, periodo=14):
    if len(precios) <= periodo:
        return None

    ganancias = []
    perdidas = []

    for i in range(1, len(precios)):
        cambio = precios[i] - precios[i - 1]
        ganancias.append(max(cambio, 0))
        perdidas.append(max(-cambio, 0))

    ganancia = sum(ganancias[:periodo]) / periodo
    perdida = sum(perdidas[:periodo]) / periodo

    for i in range(periodo, len(ganancias)):
        ganancia = (
            ganancia * (periodo - 1) + ganancias[i]
        ) / periodo

        perdida = (
            perdida * (periodo - 1) + perdidas[i]
        ) / periodo

    if perdida == 0:
        return 100.0

    rs = ganancia / perdida
    return 100 - (100 / (1 + rs))


def analizar():
    datos = obtener_datos()

    precios = [float(x[1]) for x in datos["prices"]]
    volumenes = [float(x[1]) for x in datos["total_volumes"]]

    if len(precios) < 35 or len(volumenes) < 24:
        raise ValueError("Datos históricos insuficientes")

    precio = precios[-1]
    cambio_24h = ((precio / precios[-25]) - 1) * 100

    rsi = calcular_rsi(precios)

    rapida = ema(precios, 12)
    lenta = ema(precios, 26)

    macd_linea = [
        a - b for a, b in zip(rapida, lenta)
    ]

    senal = ema(macd_linea, 9)

    macd = macd_linea[-1]
    macd_senal = senal[-1]

    volumen_actual = volumenes[-1]
    volumen_medio = sum(volumenes[-24:]) / 24

    tendencia = (
        "ALCISTA" if macd > macd_senal
        else "BAJISTA" if macd < macd_senal
        else "NEUTRAL"
    )

    puntos = 0

    if tendencia == "ALCISTA":
        puntos += 1
    elif tendencia == "BAJISTA":
        puntos -= 1

    if rsi is not None:
        if rsi < 30:
            puntos += 1
        elif rsi > 70:
            puntos -= 1

    if cambio_24h > 1:
        puntos += 1
    elif cambio_24h < -1:
        puntos -= 1

    if puntos >= 2:
        escenario = "ALCISTA"
    elif puntos <= -2:
        escenario = "BAJISTA"
    else:
        escenario = "NEUTRAL"

    confianza = min(85, 50 + abs(puntos) * 10)

    resultado = {
        "activo": "Bitcoin",
        "simbolo": "BTC",
        "precio_usd": round(precio, 2),
        "cambio_24h_pct": round(cambio_24h, 2),
        "rsi_14": round(rsi, 2) if rsi is not None else None,
        "macd": round(macd, 2),
        "macd_senal": round(macd_senal, 2),
        "tendencia": tendencia,
        "escenario_24h": escenario,
        "confianza_modelo": confianza,
        "volumen_actual": round(volumen_actual, 2),
        "volumen_medio_24h": round(volumen_medio, 2),
        "resistencia_24h": round(max(precios[-24:]), 2),
        "soporte_24h": round(min(precios[-24:]), 2),
        "actualizado_utc": datetime.now(timezone.utc).isoformat(),
        "fuente": datos["fuente"],
        "nota": "Escenario experimental, no es una probabilidad garantizada."
    }

    return resultado


if __name__ == "__main__":
    resultado = analizar()

    with open("analysis.json", "w", encoding="utf-8") as archivo:
        json.dump(resultado, archivo, ensure_ascii=False, indent=2)

    print(json.dumps(resultado, ensure_ascii=False, indent=2))
