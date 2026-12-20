import csv
from pathlib import Path


CARPETA = Path(__file__).resolve().parent

ARCHIVO_ENTRADA = CARPETA / "data" / "BTC_USD_5m_24m.csv"
ARCHIVO_SALIDA = CARPETA / "data" / "BTC_USD_5m_indicadores.csv"


def calcular_ema(valores, periodo):
    """Calcula la media móvil exponencial."""
    resultado = []
    alpha = 2 / (periodo + 1)

    ema = None

    for valor in valores:
        if ema is None:
            ema = valor
        else:
            ema = (valor * alpha) + (ema * (1 - alpha))

        resultado.append(ema)

    return resultado


def calcular_rsi(valores, periodo=14):
    """Calcula RSI utilizando suavizado de Wilder."""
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
            (promedio_ganancia * (periodo - 1) + ganancia)
            / periodo
        )

        promedio_perdida = (
            (promedio_perdida * (periodo - 1) + perdida)
            / periodo
        )

        resultado[i] = obtener_rsi(
            promedio_ganancia,
            promedio_perdida
        )

    return resultado


def calcular_media_previa(valores, periodo):
    """Promedio de los periodos anteriores, sin incluir la vela actual."""
    resultado = [None] * len(valores)

    for i in range(periodo, len(valores)):
        anteriores = valores[i - periodo:i]
        resultado[i] = sum(anteriores) / periodo

    return resultado


def cargar_velas():
    if not ARCHIVO_ENTRADA.exists():
        raise FileNotFoundError(
            f"No existe el archivo: {ARCHIVO_ENTRADA}"
        )

    with ARCHIVO_ENTRADA.open(
        "r",
        newline="",
        encoding="utf-8"
    ) as archivo:
        lector = csv.DictReader(archivo)
        velas = list(lector)

    if len(velas) < 200:
        raise ValueError(
            "No hay suficientes velas para calcular "
            "los indicadores con calentamiento adecuado."
        )

    velas.sort(key=lambda vela: vela["time"])

    return velas


def procesar_indicadores():
    velas = cargar_velas()

    cierres = [float(v["close"]) for v in velas]
    volumenes = [float(v["volume"]) for v in velas]

    ema12 = calcular_ema(cierres, 12)
    ema20 = calcular_ema(cierres, 20)
    ema26 = calcular_ema(cierres, 26)
    ema50 = calcular_ema(cierres, 50)

    macd = [
        rapida - lenta
        for rapida, lenta in zip(ema12, ema26)
    ]

    macd_senal = calcular_ema(macd, 9)
    rsi = calcular_rsi(cierres, 14)

    volumen_medio = calcular_media_previa(
        volumenes,
        20
    )

    resultados = []

    for i, vela in enumerate(velas):
        puntos = 0

        valor_rsi = rsi[i]
        valor_volumen = volumen_medio[i]

        if valor_rsi is not None and 45 <= valor_rsi <= 65:
            puntos += 20

        if macd[i] > macd_senal[i]:
            puntos += 25

        if ema20[i] > ema50[i]:
            puntos += 25

        if (
            valor_volumen is not None
            and volumenes[i] > valor_volumen
        ):
            puntos += 15

        if (
            i > 0
            and cierres[i] > cierres[i - 1]
            and cierres[i] > ema20[i]
        ):
            puntos += 15

        bajista = (
            ema20[i] < ema50[i]
            and macd[i] < macd_senal[i]
        )

        if bajista:
            senal = "BAJISTA"
        elif puntos >= 75:
            senal = "COMPRA"
        elif puntos >= 60:
            senal = "ESPERAR"
        else:
            senal = "NEUTRAL"

        resultados.append({
            **vela,
            "rsi14": (
                round(valor_rsi, 4)
                if valor_rsi is not None else ""
            ),
            "macd": round(macd[i], 8),
            "macd_signal": round(macd_senal[i], 8),
            "ema20": round(ema20[i], 8),
            "ema50": round(ema50[i], 8),
            "volume_sma20": (
                round(valor_volumen, 8)
                if valor_volumen is not None else ""
            ),
            "score_compra": puntos,
            "senal": senal
        })

    columnas = list(resultados[0].keys())

    with ARCHIVO_SALIDA.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as archivo:
        escritor = csv.DictWriter(
            archivo,
            fieldnames=columnas
        )
        escritor.writeheader()
        escritor.writerows(resultados)

    conteo = {}

    for fila in resultados:
        senal = fila["senal"]
        conteo[senal] = conteo.get(senal, 0) + 1

    print("INDICADORES CALCULADOS")
    print("Velas procesadas:", len(resultados))
    print("Señales:", conteo)
    print("Archivo:", ARCHIVO_SALIDA)


if __name__ == "__main__":
    procesar_indicadores()
