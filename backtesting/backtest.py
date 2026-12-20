from dataclasses import dataclass
from typing import Optional


@dataclass
class Config:
    capital_inicial: float = 500.0
    posicion_maxima: float = 100.0
    riesgo_por_operacion: float = 5.0
    perdida_diaria_maxima: float = 10.0
    stop_loss: float = 0.02
    comision: float = 0.001
    deslizamiento: float = 0.0005


@dataclass
class Posicion:
    cantidad_btc: float
    precio_entrada: float
    coste_total: float
    stop: float


class Backtester:
    def __init__(self, config: Config):
        self.config = config
        self.efectivo = config.capital_inicial
        self.posicion: Optional[Posicion] = None
        self.operaciones = []
        self.equity = []
        self.max_equity = config.capital_inicial
        self.max_drawdown = 0.0
        self.perdida_diaria = 0.0
        self.dia_actual = None

    def registrar_equity(self, precio):
        valor = self.efectivo
        if self.posicion:
            valor += self.posicion.cantidad_btc * precio

        self.max_equity = max(self.max_equity, valor)
        drawdown = (
            (self.max_equity - valor) / self.max_equity
            if self.max_equity else 0
        )
        self.max_drawdown = max(self.max_drawdown, drawdown)
        self.equity.append(valor)

    def comprar(self, fecha, precio):
        if self.posicion is not None:
            return

        if self.perdida_diaria >= self.config.perdida_diaria_maxima:
            return

        presupuesto = min(
            self.config.posicion_maxima,
            self.efectivo
        )

        precio_real = precio * (1 + self.config.deslizamiento)
        cantidad = presupuesto / (
            precio_real * (1 + self.config.comision)
        )

        coste = cantidad * precio_real * (
            1 + self.config.comision
        )

        if coste > self.efectivo:
            return

        self.efectivo -= coste
        stop = precio_real * (1 - self.config.stop_loss)

        self.posicion = Posicion(
            cantidad_btc=cantidad,
            precio_entrada=precio_real,
            coste_total=coste,
            stop=stop
        )

        self.operaciones.append({
            "fecha_entrada": fecha,
            "precio_entrada": precio_real,
            "cantidad_btc": cantidad,
            "tipo": "COMPRA"
        })

    def vender(self, fecha, precio, motivo):
        if self.posicion is None:
            return

        precio_real = precio * (1 - self.config.deslizamiento)
        ingreso = (
            self.posicion.cantidad_btc
            * precio_real
            * (1 - self.config.comision)
        )

        resultado = ingreso - self.posicion.coste_total
        self.efectivo += ingreso

        self.perdida_diaria += max(0, -resultado)

        self.operaciones.append({
            "fecha_salida": fecha,
            "precio_salida": precio_real,
            "resultado_neto": resultado,
            "motivo": motivo,
            "tipo": "VENTA"
        })

        self.posicion = None

    def procesar_vela(self, vela, senal):
        fecha = vela["time"]
        precio = float(vela["close"])

        dia = fecha[:10]
        if dia != self.dia_actual:
            self.dia_actual = dia
            self.perdida_diaria = 0.0

        if self.posicion:
            stop = self.posicion.stop

            if float(vela["low"]) <= stop:
                self.vender(fecha, stop, "STOP_LOSS")

            elif senal == "BAJISTA":
                self.vender(fecha, precio, "TENDENCIA_BAJISTA")

        elif senal == "COMPRA":
            self.comprar(fecha, precio)

        self.registrar_equity(precio)

    def resumen(self):
        valor_final = self.efectivo

        if self.posicion:
            return {
                "estado": "POSICION_ABIERTA",
                "efectivo": round(self.efectivo, 2),
                "valor_posicion": round(
                    self.posicion.cantidad_btc
                    * self.equity[-1], 2
                ) if self.equity else 0
            }

        ganadoras = [
            op for op in self.operaciones
            if op.get("resultado_neto", 0) > 0
        ]
        ventas = [
            op for op in self.operaciones
            if op["tipo"] == "VENTA"
        ]

        return {
            "estado": "FINALIZADO",
            "capital_inicial": self.config.capital_inicial,
            "capital_final": round(valor_final, 2),
            "ganancia_neta": round(
                valor_final - self.config.capital_inicial, 2
            ),
            "rentabilidad_pct": round(
                (valor_final / self.config.capital_inicial - 1) * 100,
                2
            ),
            "operaciones_cerradas": len(ventas),
            "operaciones_ganadoras": len(ganadoras),
            "drawdown_maximo_pct": round(
                self.max_drawdown * 100, 2
            )
        }
