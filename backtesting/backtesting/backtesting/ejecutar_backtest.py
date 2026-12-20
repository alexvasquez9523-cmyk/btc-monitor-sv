import json
from pathlib import Path

from descargar_datos import descargar_historico
from indicadores import procesar_indicadores
from backtest import ejecutar_backtest


BASE = Path(__file__).resolve().parent
RESUMEN = BASE / "data" / "resumen_descarga.json"


def ejecutar_proyecto():
    print("\n================================")
    print("BTC INVEST SV")
    print("BACKTESTING HISTORICO 24 MESES")
    print("================================")

    print("\nETAPA 1: Descargando datos...")
    descargar_historico()

    if not RESUMEN.exists():
        raise RuntimeError(
            "No se generó el resumen de descarga."
        )

    with RESUMEN.open(encoding="utf-8") as archivo:
        resumen = json.load(archivo)

    if resumen.get("estado") != "COMPLETO":
        raise RuntimeError(
            "DESCARGA INCOMPLETA. "
            "Se cancela la simulación."
        )

    print("\nETAPA 2: Calculando indicadores...")
    procesar_indicadores()

    print("\nETAPA 3: Ejecutando backtesting...")
    ejecutar_backtest()

    print("\n================================")
    print("PROCESO FINALIZADO")
    print("Revisa backtest_results.json")
    print("================================")


if __name__ == "__main__":
    ejecutar_proyecto()
