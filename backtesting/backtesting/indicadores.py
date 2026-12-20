import csv
import math
from pathlib import Path


BASE = Path(__file__).resolve().parent
CARPETA = BASE / "data"

ARCHIVO_ENTRADA = CARPETA / "BTC_USD_5m_24m.csv"
ARCHIVO_SALIDA = CARPETA / "BTC_USD_5m_indicadores.csv"


def ema(valores, periodo):
    resultado = []
    alpha = 2 / (periodo + 1)
    actual = None

    for valor in valores:
        if actual is None:
            actual = valor
        else:
            actual = alpha * valor + (1 - alpha) * actual

        resultado.append(actual)

    return resultado


def calcular_rsi(valores, periodo=14):
    resultado = [None] * len(valores)

    if len(valores) <= periodo:
        return resultado

    ganancias = []
    perdidas = []

    for i in range(1, periodo + 1):
        cambio = valores[i] - valores[i - 1]
        ganancias.append(max(cambio, 0))
        perdidas.append(max(-cambio, 0))

    promedio_ganancia = sum(ganancias) / periodo
    promedio_perdida = sum(perdidas) / periodo

    def obtener_rsi(ganancia, perdida):
        if perdida == 0:
            return 100.0 if ganancia > 0 else 50.0

        fuerza = ganancia / perdida
        return 100 - (100 / (1 + fuerza))

    resultado[periodo] = obtener_rsi(
        promedio_ganancia,
        promedio_perdida
    )

    for i in range(periodo + 1, len(valores)):
        cambio = valores[i] - valores[i - 1]

        ganancia = max(cambio, 0)
        perdida = max(-cambio, 0)

        promedio_ganancia = (
            promedio_ganancia * (periodo - 1) + ganancia
        ) / periodo

        promedio_perdida = (
            promedio_perdida * (periodo - 1) + perdida
        ) / periodo

        resultado[i] = obtener_rsi(
            promedio_ganancia,
            promedio_perdida
        )

    return resultado


def calcular_indicadores():
    if not ARCHIVO_ENTRADA.exists():
        raise FileNotFoundError(
            f"No existe {ARCHIVO_ENTRADA}"
        )

    with ARCHIVO_ENTRADA.open(
        "r",
        newline="",
        encoding="utf-8"
    ) as archivo:
        lector = csv.DictReader(archivo)
        filas = list(lector)

    if len(filas) < 100:
        raise ValueError(
            "No hay suficientes velas para calcular indicadores."
        )

    filas.sort(key=lambda fila: fila["time"])

    cierres = [float(f["close"]) for f in filas]
    volumenes = [float(f["volume"]) for f in filas]

    ema12 = ema(cierres, 12)
    ema20 = ema(cierres, 20)
    ema26 = ema(cierres, 26)
    ema50 = ema(cierres, 50)

    macd = [
        rapida - lenta
        for rapida, lenta in zip(ema12, ema26)
    ]

    senal_macd = ema(macd, 9)
    rsi14 = calcular_rsi(cierres, 14)

    resultados = []

    for i, fila in enumerate(filas):
        # Volumen promedio de las 20 velas anteriores.
        # La vela actual no se incluye.
        if i >= 20:
            volumen_promedio = sum(
                volumenes[i - 20:i]
            ) / 20
        else:
            volumen_promedio = None

        volumen_confirma = (
            volumen_promedio is not None
            and volumenes[i] > volumen_promedio
        )

        precio_sobre_ema20 = cierres[i] > ema20[i]
        tendencia_alcista = ema20[i] > ema50[i]
        macd_alcista = macd[i] > senal_macd[i]

        rsi_valor = rsi14[i]

        puntuacion = 0

        if rsi_valor is not None and 45 <= rsi_valor <= 65:
            puntuacion += 20

        if macd_alcista:
            puntuacion += 25

        if tendencia_alcista:
            puntuacion += 25

        if volumen_confirma:
            puntuacion += 15

        if precio_sobre_ema20:
            puntuacion += 15

        if (
            tendencia_alcista
            and macd_alcista
            and rsi_valor is not None
            and rsi_valor < 45
        ):
            puntuacion = min(puntuacion, 74)

        if (
            not tendencia_alcista
            and not macd_alcista
        ):
            senal = "BAJISTA"
        elif puntuacion >= 75:
            senal = "COMPRA"
        elif puntuacion >= 60:
            senal = "ESPERA"
        else:
            senal = "NEUTRAL"

        resultado = dict(fila)

        resultado.update({
            "ema12": round(ema12[i], 6),
            "ema20": round(ema20[i], 6),
            "ema26": round(ema26[i], 6),
            "ema50": round(ema50[i], 6),
            "macd": round(macd[i], 6),
            "senal_macd": round(senal_macd[i], 6),
            "rsi14": (
                round(rsi_valor, 4)
                if rsi_valor is not None
                else ""
            ),
            "volumen_promedio20": (
                round(volumen_promedio, 8)
                if volumen_promedio is not None
                else ""
            ),
            "puntuacion": puntuacion,
            "senal": senal
        })

        resultados.append(resultado)

    campos = [
        "time",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "ema12",
        "ema20",
        "ema26",
        "ema50",
        "macd",
        "senal_macd",
        "rsi14",
        "volumen_promedio20",
        "puntuacion",
        "senal"
    ]

    with ARCHIVO_SALIDA.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as archivo:
        escritor = csv.DictWriter(
            archivo,
            fieldnames=campos
        )
        escritor.writeheader()
        escritor.writerows(resultados)

    print("Indicadores calculados correctamente.")
    print(f"Velas procesadas: {len(resultados)}")
    print(f"Archivo generado: {ARCHIVO_SALIDA}")


if __name__ == "__main__":
    calcular_indicadores()
