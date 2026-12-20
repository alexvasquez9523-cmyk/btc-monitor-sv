import json
import sys
from pathlib import Path

import descargar_datos
import indicadores
import backtest


BASE = Path(__file__).resolve().parent
DATA = BASE / "data"

RESUMEN_DESCARGA = DATA / "resumen_descarga.json"
ARCHIVO_VELAS = DATA / "BTC_USD_5m_24m.csv"
ARCHIVO_INDICADORES = DATA / "BTC_USD_5m_indicadores.csv"


def leer_json(ruta):
    if not ruta.exists():
        raise FileNotFoundError(
            f"No existe el archivo: {ruta}"
        )

    with ruta.open("r", encoding="utf-8") as archivo:
        return json.load(archivo)


def validar_descarga():
    print("\nVALIDANDO DESCARGA...")

    resumen = leer_json(RESUMEN_DESCARGA)

    estado = resumen.get("estado")
    errores = resumen.get("errores_bloques", [])
    velas = resumen.get("velas_recibidas", 0)
    huecos = resumen.get("huecos_detectados", [])

    if estado != "REVISAR_INTERVALOS":
        raise RuntimeError(
            f"Estado de descarga no válido: {estado}"
        )

    if errores:
        raise RuntimeError(
            "Hay bloques de descarga fallidos."
        )

    if velas <= 0:
        raise RuntimeError(
            "No se recibieron velas."
        )

    if not ARCHIVO_VELAS.exists():
        raise FileNotFoundError(
            "No existe el CSV de velas."
        )

    print(f"Velas recibidas: {velas}")
    print(f"Huecos detectados: {len(huecos)}")

    # No se inicia el backtesting si hay intervalos
    # pendientes de revisión.
    if huecos:
        raise RuntimeError(
            "Hay intervalos sin velas. "
            "Se necesita revisar su causa antes del backtesting."
        )

    print("Descarga validada.")


def ejecutar():
    print("=" * 55)
    print("       BTC INVEST SV - BACKTESTING")
    print("=" * 55)

    print("\n1. DESCARGANDO DATOS HISTÓRICOS...")
    descargar_datos.descargar()

    print("\n2. VALIDANDO DATOS...")
    validar_descarga()

    print("\n3. CALCULANDO INDICADORES...")
    indicadores.calcular_indicadores()

    if not ARCHIVO_INDICADORES.exists():
        raise FileNotFoundError(
            "No se generó el archivo de indicadores."
        )

    print("\n4. EJECUTANDO BACKTEST...")
    backtest.ejecutar_backtest()

    print("\n" + "=" * 55)
    print("BACKTESTING FINALIZADO")
    print("=" * 55)


if __name__ == "__main__":
    try:
        ejecutar()
    except Exception as error:
        print("\nERROR EN EL PROCESO:")
        print(error)
        sys.exit(1)
