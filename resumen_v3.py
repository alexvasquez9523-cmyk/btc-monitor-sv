import json
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone

BASE = Path(__file__).resolve().parent
REG = BASE / "registros_v3"

def cargar(nombre):
    ruta = REG / nombre
    if not ruta.exists():
        return []
    datos = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        try:
            if linea.strip():
                datos.append(json.loads(linea))
        except json.JSONDecodeError:
            continue
    return datos

senales = cargar("senales_v3.jsonl")
evaluaciones = cargar("evaluaciones_v3.jsonl")

ultima = senales[-1] if senales else {}
horizontes = {}

for segundos, etiqueta in [
    (300, "5 minutos"),
    (900, "15 minutos"),
    (1800, "30 minutos"),
    (3600, "60 minutos")
]:
    grupo = [
        e for e in evaluaciones
        if e.get("horizonte_segundos") == segundos
        and e.get("direccion_correcta") is not None
    ]
    aciertos = sum(e["direccion_correcta"] is True for e in grupo)
    fallos = sum(e["direccion_correcta"] is False for e in grupo)
    total = aciertos + fallos

    horizontes[etiqueta] = {
        "evaluaciones_validas": total,
        "aciertos": aciertos,
        "fallos": fallos,
        "precision_porcentual": round(aciertos / total * 100, 1) if total else None
    }

conteo_senales = dict(Counter(s.get("senal", "SIN DATO") for s in senales))

resumen = {
    "generado_utc": datetime.now(timezone.utc).isoformat(),
    "total_senales": len(senales),
    "total_evaluaciones": len(evaluaciones),
    "conteo_senales": conteo_senales,
    "ultima_senal": ultima,
    "estadisticas_horizontes": horizontes,
    "nota": "Estadisticas experimentales; muestras pequeñas no garantizan resultados futuros."
}

destino = BASE / "v3_resumen.json"
temporal = BASE / "v3_resumen.json.tmp"
temporal.write_text(
    json.dumps(resumen, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
temporal.replace(destino)

print("RESUMEN V3 GENERADO")
print("Señales:", len(senales))
print("Evaluaciones:", len(evaluaciones))
print("Última señal:", ultima.get("senal", "SIN DATOS"))
print("Archivo:", destino)
for nombre, datos in horizontes.items():
    print(nombre, ":", datos)
