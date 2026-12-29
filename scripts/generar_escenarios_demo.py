"""Precalcula escenarios representativos del simulador para el modo demo.

Utiliza el motor real de FlotIQ (``backend.api_escenarios.simular``), por
lo que las restricciones, la factibilidad y los costes son los mismos que
en producción. Los resultados se guardan como JSON estáticos que el
frontend carga cuando el backend no está disponible.

Uso:
    python scripts/generar_escenarios_demo.py
    python scripts/generar_escenarios_demo.py --fecha 2026-11-30
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.api_escenarios import (  # noqa: E402
    SolicitudEscenario,
    simular,
)

FRONTEND_PUBLIC_DEMO = ROOT / "frontend" / "public" / "demo"
FRONTEND_DATA = ROOT / "frontend" / "src" / "data"

NOMBRES = {
    "baseline": "Baseline semanal",
    "hgb": "HistGradientBoosting",
    "ridge": "Ridge Regression",
    "rf": "Random Forest",
    "xgb": "XGBoost",
}

DIA_TEXTO = {
    "ambos": "ambos días",
    "primero": "primer día",
    "segundo": "segundo día",
}


def combinaciones() -> list[dict]:
    salida = []

    for modelo in ("hgb", "baseline"):
        for demanda in (-20, 0, 20):
            salida.append({
                "modelo": modelo,
                "cambio_demanda_pct": demanda,
                "dia_demanda": "ambos",
            })

    for demanda in (-10, 10):
        for dia in ("primero", "segundo"):
            salida.append({
                "modelo": "hgb",
                "cambio_demanda_pct": demanda,
                "dia_demanda": dia,
            })

    return salida


def slug(combo: dict) -> str:
    demanda = combo["cambio_demanda_pct"]
    signo = "p" if demanda > 0 else ("m" if demanda < 0 else "0")
    return (
        f"{combo['modelo']}-{combo['dia_demanda']}-"
        f"{signo}{abs(demanda)}"
    )


def cargar_fecha_principal() -> str:
    indice = FRONTEND_PUBLIC_DEMO / "index.json"

    if indice.is_file():
        datos = json.loads(indice.read_text(encoding="utf-8"))
        return str(datos["plan_principal"])

    plan = FRONTEND_DATA / "demoPlan.json"

    if plan.is_file():
        datos = json.loads(plan.read_text(encoding="utf-8"))
        return str(datos["demo"]["fecha_consulta"])

    raise SystemExit(
        "Genera primero el snapshot base con "
        "scripts/generar_snapshot_demo.py"
    )


def generar(fecha_texto: str) -> dict:
    fecha = date.fromisoformat(fecha_texto)
    salida = FRONTEND_PUBLIC_DEMO / "escenarios"
    salida.mkdir(parents=True, exist_ok=True)

    entradas = []
    errores = []

    for combo in combinaciones():
        identificador = slug(combo)
        etiqueta = (
            f"{NOMBRES[combo['modelo']]} · "
            f"{DIA_TEXTO[combo['dia_demanda']]} · "
            f"{combo['cambio_demanda_pct']:+d} % demanda"
        )

        print(f"Calculando {etiqueta} ...", flush=True)

        try:
            respuesta = simular(SolicitudEscenario(
                fecha_consulta=fecha,
                modelo=combo["modelo"],
                cambio_demanda_pct=combo["cambio_demanda_pct"],
                dia_demanda=combo["dia_demanda"],
            ))
        except Exception as error:  # noqa: BLE001
            errores.append(f"{etiqueta}: {error}")
            print(f"  omitido: {error}", flush=True)
            continue

        respuesta["demo_escenario"] = {
            "id": identificador,
            "etiqueta": etiqueta,
            "precalculado_en_utc": datetime.now(
                timezone.utc
            ).isoformat(timespec="seconds"),
            "motor": "backend.api_escenarios.simular",
        }

        archivo = salida / f"{identificador}.json"
        archivo.write_text(
            json.dumps(
                respuesta,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        entradas.append({
            "id": identificador,
            "etiqueta": etiqueta,
            "modelo": combo["modelo"],
            "nombre_modelo": NOMBRES[combo["modelo"]],
            "dia_demanda": combo["dia_demanda"],
            "cambio_demanda_pct": combo["cambio_demanda_pct"],
            "coste_estimado_eur": respuesta["resumen"][
                "coste_estimado_eur"
            ],
            "energia_red_kwh": respuesta["resumen"]["energia_red_kwh"],
            "estado_solver": respuesta["resumen"]["estado_solver"],
            "factibilidad_validada": respuesta["resumen"][
                "factibilidad_validada"
            ],
            "optimalidad_certificada": respuesta["resumen"][
                "optimalidad_certificada"
            ],
            "archivo": f"/demo/escenarios/{identificador}.json",
        })

    indice = {
        "fecha_consulta": fecha_texto,
        "generado_en_utc": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "tipo_datos": "escenario_simulado_precalculado",
        "advertencia": (
            "Escenarios precalculados con el motor real de FLOTIQ. "
            "Las restricciones, factibilidad y costes no se han "
            "modificado. Son simulaciones, no ahorros demostrados."
        ),
        "escenarios": entradas,
        "errores": errores,
    }

    (salida / "index.json").write_text(
        json.dumps(
            indice,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(
        f"Escenarios generados: {len(entradas)} "
        f"(omitidos: {len(errores)})"
    )
    return indice


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fecha", default=None)
    args = parser.parse_args()

    fecha = args.fecha or cargar_fecha_principal()
    generar(fecha)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
