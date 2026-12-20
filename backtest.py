import csv
import json
from pathlib import Path
from datetime import datetime, timezone


BASE = Path(__file__).resolve().parent
CONFIG_FILE = BASE / "config.json"
DATA_FILE = BASE / "data" / "BTC_USD_5m_indicadores.csv"
RESULT_FILE = BASE / "data" / "backtest_results.json"


def cargar_json(ruta):
    with ruta.open(encoding="utf-8") as archivo:
        return json.load(archivo)


def leer_velas():
    if not DATA_FILE.exists():
        raise FileNotFoundError(
            "Falta BTC_USD_5m_indicadores.csv"
        )

    with DATA_FILE.open(
        newline="",
        encoding="utf-8"
    ) as archivo:
        velas = list(csv.DictReader(archivo))

    if len(velas) < 200:
        raise ValueError("Datos históricos insuficientes.")

    velas.sort(key=lambda x: x["time"])

    anterior = None

    for vela in velas:
        fecha = datetime.fromisoformat(
            vela["time"].replace("Z", "+00:00")
        )

        if fecha.tzinfo is None:
            raise ValueError("Fecha sin zona horaria.")

        apertura = float(vela["open"])
        maximo = float(vela["high"])
        minimo = float(vela["low"])
        cierre = float(vela["close"])
        volumen = float(vela["volume"])

        if (
            min(apertura, maximo, minimo, cierre) <= 0
            or volumen < 0
            or minimo > maximo
            or minimo > apertura
            or minimo > cierre
            or maximo < apertura
            or maximo < cierre
        ):
            raise ValueError(
                f"Vela inválida: {vela['time']}"
            )

        if anterior is not None:
            diferencia = (
                fecha - anterior
            ).total_seconds()

            if diferencia != 300:
                raise ValueError(
                    "Intervalos faltantes o duplicados. "
                    "No se ejecutará el backtesting."
                )

        anterior = fecha

    return velas


def ejecutar_backtest():
    config = cargar_json(CONFIG_FILE)
    velas = leer_velas()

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

    if (
        capital_inicial <= 0
        or posicion_maxima <= 0
        or riesgo_maximo <= 0
        or perdida_diaria_maxima <= 0
        or not 0 < stop_pct < 1
        or not 0 <= comision < 1
        or not 0 <= deslizamiento < 1
        or not 0 < distancia_trailing < 1
        or not 0 < activar_trailing < 1
    ):
        raise ValueError(
            "Configuración de capital o protección inválida."
        )

    efectivo = capital_inicial
    posicion = None

    compra_pendiente = False
    salida_pendiente = False

    operaciones = []
    curva = []

    dia_actual = None
    equity_inicio_dia = capital_inicial
    bloquear_compras = False

    maximo_equity = capital_inicial
    drawdown_maximo = 0.0

    comisiones_totales = 0.0
    dias_bloqueados = set()

    def valor_cuenta(precio):
        if posicion is None:
            return efectivo

        return efectivo + posicion["cantidad"] * precio

    def vender(precio_referencia, fecha, motivo):
        nonlocal efectivo, posicion
        nonlocal comisiones_totales

        precio_venta = (
            precio_referencia * (1 - deslizamiento)
        )

        comision_venta = (
            posicion["cantidad"]
            * precio_venta
            * comision
        )

        ingreso = (
            posicion["cantidad"] * precio_venta
            - comision_venta
        )

        resultado_neto = ingreso - posicion["coste"]

        efectivo += ingreso
        comisiones_totales += comision_venta

        operaciones.append({
            "entrada": posicion["fecha"],
            "salida": fecha,
            "precio_entrada": round(
                posicion["precio"], 8
            ),
            "precio_salida": round(
                precio_venta, 8
            ),
            "cantidad_btc": round(
                posicion["cantidad"], 10
            ),
            "coste_entrada": round(
                posicion["coste"], 4
            ),
            "resultado_neto": round(
                resultado_neto, 4
            ),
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

        # 1. Ejecutar salida bajista pendiente
        # al inicio de la siguiente vela.
        if salida_pendiente and posicion is not None:
            vender(
                apertura,
                fecha,
                "TENDENCIA_BAJISTA"
            )
            salida_pendiente = False

        # 2. Ejecutar compra pendiente en apertura.
        if compra_pendiente:
            compra_pendiente = False

            if posicion is None and not bloquear_compras:
                precio_compra = (
                    apertura * (1 + deslizamiento)
                )

                precio_stop_estimado = (
                    precio_compra * (1 - stop_pct)
                )

                coste_por_btc = (
                    precio_compra * (1 + comision)
                )

                ingreso_stop_por_btc = (
                    precio_stop_estimado
                    * (1 - deslizamiento)
                    * (1 - comision)
                )

                riesgo_por_btc = (
                    coste_por_btc - ingreso_stop_por_btc
                )

                if riesgo_por_btc <= 0:
                    raise ValueError(
                        "Riesgo por BTC inválido."
                    )

                cantidad_riesgo = (
                    riesgo_maximo / riesgo_por_btc
                )

                cantidad_maxima = (
                    posicion_maxima / coste_por_btc
                )

                cantidad_efectivo = (
                    efectivo / coste_por_btc
                )

                cantidad = min(
                    cantidad_riesgo,
                    cantidad_maxima,
                    cantidad_efectivo
                )

                coste = cantidad * coste_por_btc

                if cantidad > 0 and coste <= efectivo:
                    efectivo -= coste

                    comision_entrada = (
                        cantidad * precio_compra * comision
                    )

                    comisiones_totales += comision_entrada

                    posicion = {
                        "cantidad": cantidad,
                        "precio": precio_compra,
                        "coste": coste,
                        "stop": precio_compra * (
                            1 - stop_pct
                        ),
                        "trailing_activo": False,
                        "fecha": fecha
                    }

        # 3. Revisar stop existente.
        # El trailing nuevo nunca se usa en esta misma vela.
        if posicion is not None:
            stop_actual = posicion["stop"]

            stop_activado = minimo <= stop_actual

            # 4. Comprobar límite de pérdida diaria.
            precio_limite_diario = (
                equity_inicio_dia
                - perdida_diaria_maxima
                - efectivo
            ) / posicion["cantidad"]

            limite_diario_activado = (
                precio_limite_diario > 0
                and minimo <= precio_limite_diario
            )

            salidas = []

            if stop_activado:
                precio_stop = min(
                    apertura,
                    stop_actual
                )

                salidas.append((
                    precio_stop,
                    "STOP_LOSS_O_TRAILING"
                ))

            if limite_diario_activado:
                precio_diario = min(
                    apertura,
                    precio_limite_diario
                )

                salidas.append((
                    precio_diario,
                    "LIMITE_PERDIDA_DIARIA"
                ))

            if salidas:
                # Si ambos niveles se alcanzan en una vela,
                # usamos el precio más desfavorable.
                precio_salida, motivo = min(
                    salidas,
                    key=lambda x: x[0]
                )

                vender(
                    precio_salida,
                    fecha,
                    motivo
                )

                bloquear_compras = True
                dias_bloqueados.add(dia)

            elif senal == "BAJISTA":
                salida_pendiente = True

            else:
                # Actualizar trailing al cierre lógico de la vela.
                # El nuevo stop solo se evalúa desde la próxima.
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

        # 5. Control de pérdida diaria al cierre.
        equity_actual = valor_cuenta(cierre)

        perdida_dia = max(
            0,
            equity_inicio_dia - equity_actual
        )

        if perdida_dia >= perdida_diaria_maxima:
            bloquear_compras = True
            dias_bloqueados.add(dia)

        # 6. Registrar nueva señal.
        if (
            posicion is None
            and not bloquear_compras
            and not compra_pendiente
            and not salida_pendiente
            and senal == "COMPRA"
        ):
            compra_pendiente = True

        curva.append({
            "fecha": fecha,
            "capital": round(equity_actual, 4),
            "efectivo": round(efectivo, 4),
            "posicion_abierta": posicion is not None,
            "bloqueado": bloquear_compras
        })

        maximo_equity = max(
            maximo_equity,
            equity_actual
        )

        drawdown = (
            (maximo_equity - equity_actual)
            / maximo_equity
        )

        drawdown_maximo = max(
            drawdown_maximo,
            drawdown
        )

    # 7. Valoración final.
    ultimo_precio = float(velas[-1]["close"])

    capital_final = valor_cuenta(ultimo_precio)

    # Valor estimado si se liquidara la posición final.
    if posicion is not None:
        precio_liquidacion = (
            ultimo_precio * (1 - deslizamiento)
        )

        capital_final_liquidado = (
            efectivo
            + posicion["cantidad"]
            * precio_liquidacion
            * (1 - comision)
        )
    else:
        capital_final_liquidado = efectivo

    ganadoras = [
        op for op in operaciones
        if op["resultado_neto"] > 0
    ]

    perdedoras = [
        op for op in operaciones
        if op["resultado_neto"] < 0
    ]

    beneficio_bruto = sum(
        op["resultado_neto"]
        for op in ganadoras
    )

    perdida_bruta = abs(sum(
        op["resultado_neto"]
        for op in perdedoras
    ))

    profit_factor = (
        beneficio_bruto / perdida_bruta
        if perdida_bruta > 0
        else None
    )

    # 8. Comparación con comprar y mantener.
    precio_inicial = float(velas[0]["open"])

    precio_compra_bh = (
        precio_inicial * (1 + deslizamiento)
    )

    coste_unitario_bh = (
        precio_compra_bh * (1 + comision)
    )

    cantidad_bh = (
        capital_inicial / coste_unitario_bh
    )

    precio_venta_bh = (
        ultimo_precio * (1 - deslizamiento)
    )

    valor_bh = (
        cantidad_bh
        * precio_venta_bh
        * (1 - comision)
    )

    resultado = {
        "proyecto": "BTC INVEST SV",
        "estado": "SIMULACION_HISTORICA",
        "mercado": "BTC-USD SPOT",
        "intervalo": "5 minutos",
        "velas_procesadas": len(velas),

        "capital_inicial": round(
            capital_inicial, 2
        ),

        "capital_final": round(
            capital_final, 2
        ),

        "capital_final_liquidado": round(
            capital_final_liquidado, 2
        ),

        "ganancia_neta_liquidada": round(
            capital_final_liquidado - capital_inicial,
            2
        ),

        "rentabilidad_pct": round(
            (
                capital_final_liquidado
                / capital_inicial - 1
            ) * 100,
            2
        ),

        "operaciones_cerradas": len(operaciones),
        "operaciones_ganadoras": len(ganadoras),
        "operaciones_perdedoras": len(perdedoras),

        "tasa_acierto_pct": round(
            len(ganadoras) / len(operaciones) * 100,
            2
        ) if operaciones else 0,

        "beneficio_bruto": round(
            beneficio_bruto, 2
        ),

        "perdida_bruta": round(
            perdida_bruta, 2
        ),

        "profit_factor": (
            round(profit_factor, 4)
            if profit_factor is not None
            else None
        ),

        "drawdown_maximo_pct": round(
            drawdown_maximo * 100, 2
        ),

        "comisiones_totales": round(
            comisiones_totales, 4
        ),

        "dias_bloqueados": len(dias_bloqueados),

        "capital_final_buy_hold": round(
            valor_bh, 2
        ),

        "posicion_abierta": posicion is not None,

        "advertencia": (
            "Simulación histórica. No representa "
            "resultados garantizados ni operaciones reales."
        ),

        "operaciones": operaciones,
        "curva_capital": curva
    }

    RESULT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with RESULT_FILE.open(
        "w",
        encoding="utf-8"
    ) as archivo:
        json.dump(
            resultado,
            archivo,
            indent=4,
            ensure_ascii=False
        )

    print("\nRESULTADOS BTC INVEST SV")
    print(json.dumps(
        resultado,
        indent=4,
        ensure_ascii=False
    ))


if __name__ == "__main__":
    ejecutar_backtest()
