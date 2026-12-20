import csv
import json
from pathlib import Path
from datetime import datetime


BASE = Path(__file__).resolve().parent
CONFIG_FILE = BASE / "config.json"
DATA_FILE = BASE / "data" / "BTC_USD_5m_indicadores.csv"
RESULT_FILE = BASE / "data" / "backtest_results.json"


def cargar_json(ruta):
    with ruta.open(encoding="utf-8") as f:
        return json.load(f)


def ejecutar_backtest():
    config = cargar_json(CONFIG_FILE)

    if not DATA_FILE.exists():
        raise FileNotFoundError(
            "Falta BTC_USD_5m_indicadores.csv"
        )

    capital_inicial = float(
        config["capital"]["inicial_usd"]
    )
    posicion_maxima = float(
        config["capital"]["posicion_maxima_usd"]
    )
    riesgo_maximo = float(
        config["capital"]["riesgo_maximo_operacion_usd"]
    )
    perdida_diaria_maxima = float(
        config["capital"]["perdida_maxima_diaria_usd"]
    )

    comision = float(config["costos"]["comision"])
    deslizamiento = float(
        config["costos"]["deslizamiento"]
    )

    stop_pct = (
        float(config["proteccion"]["stop_loss_pct"]) / 100
    )
    activar_trailing = (
        float(config["proteccion"]["activar_trailing_pct"])
        / 100
    )
    distancia_trailing = (
        float(config["proteccion"]["trailing_distancia_pct"])
        / 100
    )

    velas = []

    with DATA_FILE.open(
        newline="",
        encoding="utf-8"
    ) as archivo:
        lector = csv.DictReader(archivo)
        velas = list(lector)

    if len(velas) < 200:
        raise ValueError("Datos históricos insuficientes.")

    velas.sort(key=lambda x: x["time"])

    # Verificar intervalos de cinco minutos.
    for anterior, actual in zip(velas, velas[1:]):
        t1 = datetime.fromisoformat(
            anterior["time"].replace("Z", "+00:00")
        )
        t2 = datetime.fromisoformat(
            actual["time"].replace("Z", "+00:00")
        )

        diferencia = (t2 - t1).total_seconds()

        if diferencia != 300:
            raise ValueError(
                "Hay intervalos faltantes o duplicados "
                "en los datos. No se ejecutará la prueba."
            )

    efectivo = capital_inicial
    posicion = None
    compra_pendiente = False

    operaciones = []
    curva = []

    dia_actual = None
    equity_inicio_dia = capital_inicial
    bloquear_compras = False

    def valor_cuenta(precio):
        if posicion is None:
            return efectivo

        return (
            efectivo
            + posicion["cantidad"] * precio
        )

    def vender(precio, fecha, motivo):
        nonlocal efectivo, posicion

        precio_venta = precio * (1 - deslizamiento)

        ingreso = (
            posicion["cantidad"]
            * precio_venta
            * (1 - comision)
        )

        resultado = ingreso - posicion["coste"]

        efectivo += ingreso

        operaciones.append({
            "entrada": posicion["fecha"],
            "salida": fecha,
            "precio_entrada": posicion["precio"],
            "precio_salida": precio_venta,
            "cantidad_btc": posicion["cantidad"],
            "resultado_neto": resultado,
            "motivo": motivo
        })

        posicion = None

    for vela in velas:
        fecha = vela["time"]
        apertura = float(vela["open"])
        maximo = float(vela["high"])
        minimo = float(vela["low"])
        cierre = float(vela["close"])

        senal = vela["senal"]

        dia = fecha[:10]

        if dia != dia_actual:
            dia_actual = dia
            equity_inicio_dia = valor_cuenta(apertura)
            bloquear_compras = False

        # Ejecutar compra pendiente al inicio
        # de la nueva vela, no en la vela de la señal.
        if compra_pendiente and posicion is None:
            compra_pendiente = False

            if not bloquear_compras:
                presupuesto_riesgo = (
                    riesgo_maximo / stop_pct
                )

                presupuesto = min(
                    posicion_maxima,
                    presupuesto_riesgo,
                    efectivo / (1 + comision)
                )

                precio_compra = (
                    apertura * (1 + deslizamiento)
                )

                cantidad = (
                    presupuesto
                    / (precio_compra * (1 + comision))
                )

                coste = (
                    cantidad
                    * precio_compra
                    * (1 + comision)
                )

                if cantidad > 0 and coste <= efectivo:
                    efectivo -= coste

                    posicion = {
                        "cantidad": cantidad,
                        "precio": precio_compra,
                        "coste": coste,
                        "stop": precio_compra * (1 - stop_pct),
                        "trailing_activo": False,
                        "fecha": fecha
                    }

        # Revisar stop antes de actualizar trailing.
        if posicion is not None:
            stop = posicion["stop"]

            if minimo <= stop:
                # Si el mercado abre por debajo del stop,
                # asumir ejecución a la apertura.
                precio_salida = min(apertura, stop)

                vender(
                    precio_salida,
                    fecha,
                    "STOP_LOSS_O_TRAILING"
                )

            elif senal == "BAJISTA":
                vender(
                    cierre,
                    fecha,
                    "TENDENCIA_BAJISTA"
                )

            else:
                # El nuevo trailing se aplica desde
                # la siguiente vela.
                if maximo >= posicion["precio"] * (
                    1 + activar_trailing
                ):
                    posicion["trailing_activo"] = True

                if posicion["trailing_activo"]:
                    nuevo_stop = (
                        maximo * (1 - distancia_trailing)
                    )

                    posicion["stop"] = max(
                        posicion["stop"],
                        nuevo_stop
                    )

        # Medir pérdidas diarias con valoración
        # de la posición a precio de cierre.
        equity_actual = valor_cuenta(cierre)

        perdida_dia = max(
            0,
            equity_inicio_dia - equity_actual
        )

        if perdida_dia >= perdida_diaria_maxima:
            bloquear_compras = True

        # Las señales se conocen al cierre.
        # La compra se ejecutará en la siguiente apertura.
        if (
            posicion is None
            and not bloquear_compras
            and senal == "COMPRA"
        ):
            compra_pendiente = True

        curva.append({
            "fecha": fecha,
            "capital": round(equity_actual, 4)
        })

    # Valoración final, incluyendo BTC abierto.
    ultimo_precio = float(velas[-1]["close"])
    capital_final = valor_cuenta(ultimo_precio)

    ventas = operaciones
    ganadoras = [
        op for op in ventas
        if op["resultado_neto"] > 0
    ]

    maximo_equity = capital_inicial
    drawdown_maximo = 0

    for punto in curva:
        valor = punto["capital"]
        maximo_equity = max(maximo_equity, valor)

        drawdown = (
            (maximo_equity - valor) / maximo_equity
        )

        drawdown_maximo = max(
            drawdown_maximo,
            drawdown
        )

    # Comparación: comprar y mantener BTC.
    primer_precio = float(velas[0]["close"])
    precio_compra_bh = primer_precio * (
        1 + deslizamiento
    )

    coste_bh = capital_inicial
    cantidad_bh = (
        coste_bh
        / (precio_compra_bh * (1 + comision))
    )

    valor_bh = (
        cantidad_bh
        * ultimo_precio
        * (1 - comision)
    )

    resultado = {
        "proyecto": "BTC INVEST SV",
        "estado": "FINALIZADO",
        "velas_procesadas": len(velas),
        "capital_inicial": round(capital_inicial, 2),
        "capital_final": round(capital_final, 2),
        "ganancia_neta": round(
            capital_final - capital_inicial, 2
        ),
        "rentabilidad_pct": round(
            (capital_final / capital_inicial - 1) * 100,
            2
        ),
        "operaciones_cerradas": len(ventas),
        "operaciones_ganadoras": len(ganadoras),
        "tasa_acierto_pct": round(
            len(ganadoras) / len(ventas) * 100, 2
        ) if ventas else 0,
        "drawdown_maximo_pct": round(
            drawdown_maximo * 100, 2
        ),
        "capital_final_buy_hold": round(valor_bh, 2),
        "posicion_abierta": posicion is not None,
        "operaciones": operaciones,
        "curva_capital": curva
    }

    RESULT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with RESULT_FILE.open("w", encoding="utf-8") as f:
        json.dump(
            resultado,
            f,
            indent=4,
            ensure_ascii=False
        )

    print(json.dumps(
        resultado,
        indent=4,
        ensure_ascii=False
    ))


if __name__ == "__main__":
    ejecutar_backtest()
