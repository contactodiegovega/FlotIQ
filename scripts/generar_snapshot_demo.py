"""Genera snapshots estaticos para el modo demo de FlotIQ.

Lee la ultima planificacion validada real de ``data/processed`` y
escribe una copia optimizada en el frontend. De este modo el dashboard
funciona aunque Render (FastAPI) este suspendido o la actualizacion
diaria haya fallado.

No inventa datos: reutiliza exactamente las mismas funciones que la API
(``backend.api_48h``) y valida la integridad antes de publicar. Si la
validacion falla, no escribe nada y termina con error.

Uso:
    python scripts/generar_snapshot_demo.py
    python scripts/generar_snapshot_demo.py --max-planes 5
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import api_48h  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
FRONTEND_DATA = ROOT / "frontend" / "src" / "data"
FRONTEND_PUBLIC_DEMO = ROOT / "frontend" / "public" / "demo"
FRONTEND_PUBLIC_PLANES = FRONTEND_PUBLIC_DEMO / "planes"

ZONA = "Europe/Madrid"
VEHICULOS_ESPERADOS = 50
HORAS_ESPERADAS = 48


def _json_compacto(datos) -> str:
    return json.dumps(
        datos,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def _escribir(ruta: Path, datos) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(_json_compacto(datos), encoding="utf-8")


def _float_ok(valor) -> bool:
    try:
        return math.isfinite(float(valor))
    except (TypeError, ValueError):
        return False


def cargar_plan_validado(fecha: date) -> dict:
    """Construye el payload exacto que consume el dashboard y lo valida."""

    texto = fecha.isoformat()

    resumen = api_48h.resumen_48h(fecha)
    precios = api_48h.precios_48h(fecha)
    flota = api_48h.flota_48h(fecha)
    calendario = api_48h.calendario_48h(fecha)

    if resumen.get("factibilidad_validada") is not True:
        raise ValueError(f"El plan {texto} no esta validado")

    if resumen.get("vehiculos") != VEHICULOS_ESPERADOS:
        raise ValueError(f"El plan {texto} no tiene 50 vehiculos")

    if resumen.get("horas") != HORAS_ESPERADAS:
        raise ValueError(f"El plan {texto} no cubre 48 horas")

    registros_precio = precios["registros"]
    registros_flota = flota["registros"]
    registros_calendario = calendario["registros"]

    if len(registros_precio) != HORAS_ESPERADAS:
        raise ValueError(f"Precios incompletos para {texto}")

    if len(registros_flota) != HORAS_ESPERADAS:
        raise ValueError(f"Resumen de flota incompleto para {texto}")

    if len(registros_calendario) != (
        VEHICULOS_ESPERADOS * HORAS_ESPERADAS
    ):
        raise ValueError(f"Calendario incompleto para {texto}")

    claves = {
        (r["vehicle_id"], r["fecha_local"])
        for r in registros_calendario
    }

    if len(claves) != len(registros_calendario):
        raise ValueError(f"Calendario con duplicados para {texto}")

    if len(calendario["vehiculos"]) != VEHICULOS_ESPERADOS:
        raise ValueError(f"Faltan vehiculos en el calendario {texto}")

    for valor in (
        resumen.get("coste_estimado_eur"),
        resumen.get("energia_red_kwh"),
    ):
        if not _float_ok(valor) or float(valor) < 0:
            raise ValueError(f"Totales invalidos para {texto}")

    if not _float_ok(resumen.get("continuidad", {}).get("soc_minimo_pct")):
        raise ValueError(f"Continuidad invalida para {texto}")

    energia_flota = sum(
        float(r["energia_red_kwh"]) for r in registros_flota
    )
    coste_flota = sum(
        float(r["coste_estimado_eur"]) for r in registros_flota
    )
    energia_calendario = sum(
        float(r["energia_red_kwh"]) for r in registros_calendario
    )

    if not math.isclose(
        energia_flota,
        float(resumen["energia_red_kwh"]),
        rel_tol=1e-6,
        abs_tol=0.02,
    ):
        raise ValueError(f"Energia de flota no cuadra en {texto}")

    if not math.isclose(
        coste_flota,
        float(resumen["coste_estimado_eur"]),
        rel_tol=1e-6,
        abs_tol=0.02,
    ):
        raise ValueError(f"Coste de flota no cuadra en {texto}")

    if not math.isclose(
        energia_calendario,
        energia_flota,
        rel_tol=1e-6,
        abs_tol=0.02,
    ):
        raise ValueError(f"Energia del calendario no cuadra en {texto}")

    archivos = [
        api_48h._ruta("plan", texto),  # noqa: SLF001
        api_48h._ruta("plan", texto, "json"),  # noqa: SLF001
        api_48h._ruta("precios", texto),  # noqa: SLF001
        api_48h._ruta("operaciones", texto),  # noqa: SLF001
        api_48h._ruta(
            "baterias",
            (fecha + timedelta(days=2)).isoformat(),
            "json",
        ),  # noqa: SLF001
    ]

    for archivo in archivos:
        if not archivo.is_file():
            raise ValueError(f"Falta el archivo {archivo.name}")

    return {
        "resumen": resumen,
        "precios": precios["registros"],
        "flota": registros_flota,
        "calendario": calendario,
        "demo": {
            "modo": "demostracion_estatica",
            "etiqueta": (
                "Entorno de demostración · Planificación simulada"
            ),
            "fecha_consulta": texto,
            "generado_en_utc": datetime.now(
                timezone.utc
            ).isoformat(timespec="seconds"),
            "archivos_origen": [
                str(a.relative_to(ROOT)).replace("\\", "/")
                for a in archivos
            ],
            "procedencia": (
                "Última planificación completa y validada del "
                "repositorio (GitHub Actions + motor FLOTIQ)."
            ),
            "tipo_datos": "simulacion_historica",
            "advertencia": (
                "Planificación histórica simulada. Los precios son "
                "estimaciones ML, las operaciones y baterías son "
                "simuladas y los cargadores son asignaciones virtuales."
            ),
        },
    }


def _turnos_historicos() -> pd.DataFrame:
    ruta = PROCESSED / "battery_shifts_202609.csv"

    if not ruta.is_file():
        return pd.DataFrame()

    datos = pd.read_csv(ruta)

    datos["start_time"] = pd.to_datetime(datos["start_time"])
    datos["end_time"] = pd.to_datetime(datos["end_time"])
    datos["shift_date"] = datos["start_time"].dt.date

    if "full_name" not in datos.columns:
        datos["full_name"] = datos["driver_id"]

    if "shift_type" not in datos.columns:
        datos["shift_type"] = "historico"

    return datos


def cargar_conductores(fecha: date) -> dict:
    """Replica la proyección de turnos que hace el backend, sin BD."""

    historico = _turnos_historicos()

    if historico.empty:
        return {
            "fecha_consulta": fecha.isoformat(),
            "tipo_datos": "demo_sin_turnos",
            "total_turnos": 0,
            "total_conductores": 0,
            "turnos": [],
            "advertencia": (
                "No se encontró la semana histórica de turnos para "
                "generar el snapshot de demostración."
            ),
        }

    semana_historica = date(2026, 9, 21)
    inicio_plan = fecha + timedelta(days=1)
    turnos = []

    for desplazamiento in range(2):
        dia_futuro = inicio_plan + timedelta(days=desplazamiento)
        inicio_dia = pd.Timestamp(dia_futuro, tz=ZONA)
        fin_dia = pd.Timestamp(dia_futuro + timedelta(days=1), tz=ZONA)

        for retroceso in (1, 0):
            fecha_origen_futura = dia_futuro - timedelta(days=retroceso)
            fecha_historica = semana_historica + timedelta(
                days=fecha_origen_futura.weekday()
            )

            seleccion = historico.loc[
                historico["shift_date"] == fecha_historica
            ]

            for fila in seleccion.itertuples(index=False):
                origen = pd.Timestamp(fila.start_time)
                fin_origen = pd.Timestamp(fila.end_time)

                salto = (fecha_origen_futura - fecha_historica).days
                inicio_estimado = (
                    origen + pd.Timedelta(days=salto)
                ).tz_localize(ZONA)
                fin_estimado = (
                    fin_origen + pd.Timedelta(days=salto)
                ).tz_localize(ZONA)

                if fin_estimado <= inicio_estimado:
                    continue

                inicio_visible = max(inicio_estimado, inicio_dia)
                fin_visible = min(fin_estimado, fin_dia)

                if fin_visible <= inicio_visible:
                    continue

                conductor = str(fila.driver_id)
                nombre = (
                    str(fila.full_name)
                    if pd.notna(fila.full_name)
                    else conductor
                )

                turnos.append({
                    "dia": dia_futuro.isoformat(),
                    "conductor_id": conductor,
                    "nombre": nombre,
                    "vehiculo_id": str(fila.vehicle_id),
                    "tipo_turno": str(fila.shift_type),
                    "inicio_local": inicio_visible.isoformat(),
                    "fin_local": fin_visible.isoformat(),
                    "horas": round(
                        (fin_visible - inicio_visible).total_seconds()
                        / 3600,
                        2,
                    ),
                    "turno_historico_id": str(fila.shift_id),
                })

    turnos.sort(
        key=lambda t: (
            t["dia"],
            t["inicio_local"],
            t["conductor_id"],
        )
    )

    return {
        "fecha_consulta": fecha.isoformat(),
        "tipo_datos": "replica_historica_simulada",
        "semana_historica": "2026-09-21 a 2026-09-27",
        "total_turnos": len(turnos),
        "total_conductores": len({
            t["conductor_id"] for t in turnos
        }),
        "turnos": turnos,
        "advertencia": (
            "Snapshot de demostración: los turnos proceden de una "
            "semana histórica replicada por día de la semana. "
            "No son turnos futuros confirmados."
        ),
    }


def fechas_validadas(limite: int | None = None) -> list[str]:
    """Devuelve fechas con plan, precios, operaciones y estado."""

    candidatas = sorted(
        {
            archivo.stem.removeprefix("planificacion_ml_48h_")
            for archivo in PROCESSED.glob(
                "planificacion_ml_48h_????-??-??.parquet"
            )
        },
        reverse=True,
    )

    validas = []

    for texto in candidatas:
        try:
            fecha = date.fromisoformat(texto)
        except ValueError:
            continue

        siguiente = (fecha + timedelta(days=2)).isoformat()

        necesarios = [
            PROCESSED / f"planificacion_ml_48h_{texto}.json",
            PROCESSED / f"prediccion_ml_48h_emitida_{texto}.parquet",
            PROCESSED / f"prevision_operaciones_48h_emitida_{texto}.parquet",
            PROCESSED / f"estado_baterias_{siguiente}.json",
        ]

        if all(ruta.is_file() for ruta in necesarios):
            validas.append(texto)

        if limite is not None and len(validas) >= limite:
            break

    return validas


def generar(max_planes: int = 5) -> dict:
    fechas = fechas_validadas(limite=max_planes)

    if not fechas:
        raise SystemExit(
            "No hay planificaciones validadas para generar el snapshot."
        )

    errores = []
    planes = []

    for texto in fechas:
        try:
            plan = cargar_plan_validado(date.fromisoformat(texto))
            planes.append((texto, plan))
        except Exception as error:  # noqa: BLE001
            errores.append(f"{texto}: {error}")

    if not planes:
        raise SystemExit(
            "Ninguna planificación superó la validación:\n"
            + "\n".join(errores)
        )

    principal_texto, principal = planes[0]

    principal["demo"]["fechas_disponibles"] = [
        texto for texto, _ in planes
    ]
    principal["demo"]["plan_principal"] = principal_texto
    principal["demo"]["planes_estaticos"] = [
        f"/demo/planes/{texto}.json" for texto, _ in planes
    ]

    # El plan principal se importa directamente en el bundle del
    # dashboard para que el primer render no dependa de la red.
    _escribir(FRONTEND_DATA / "demoPlan.json", principal)
    _escribir(FRONTEND_PUBLIC_DEMO / "plan.json", principal)

    planes_escritos = []

    for texto, plan in planes:
        _escribir(FRONTEND_PUBLIC_PLANES / f"{texto}.json", plan)
        planes_escritos.append(texto)

    conductores = cargar_conductores(
        date.fromisoformat(principal_texto)
    )
    _escribir(
        FRONTEND_PUBLIC_DEMO / "conductores.json",
        conductores,
    )

    turnos_por_fecha = {}

    for texto, _ in planes:
        turnos = cargar_conductores(date.fromisoformat(texto))
        destino = FRONTEND_PUBLIC_DEMO / "conductores" / f"{texto}.json"
        _escribir(destino, turnos)
        turnos_por_fecha[texto] = str(
            destino.relative_to(ROOT / "frontend" / "public")
        ).replace("\\", "/")

    _escribir(
        FRONTEND_PUBLIC_DEMO / "conductores" / "index.json",
        {
            "fechas": turnos_por_fecha,
            "advertencia": (
                "Turnos proyectados desde una semana histórica. "
                "No son turnos futuros confirmados."
            ),
        },
    )

    indice = {
        "plan_principal": principal_texto,
        "fechas_disponibles": planes_escritos,
        "planes": [
            {
                "fecha": texto,
                "fecha_inicio": plan["resumen"]["inicio"],
                "fecha_fin_exclusiva": plan["resumen"]["fin_exclusivo"],
                "coste_estimado_eur": plan["resumen"][
                    "coste_estimado_eur"
                ],
                "energia_red_kwh": plan["resumen"]["energia_red_kwh"],
                "factibilidad_validada": plan["resumen"][
                    "factibilidad_validada"
                ],
                "archivo": f"/demo/planes/{texto}.json",
            }
            for texto, plan in planes
        ],
        "generado_en_utc": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "tipo_datos": "simulacion_historica",
        "etiqueta": "Entorno de demostración · Planificación simulada",
        "turnos_por_fecha": turnos_por_fecha,
    }

    _escribir(FRONTEND_PUBLIC_DEMO / "index.json", indice)

    print("Snapshot de demostración generado")
    print("Plan principal:", principal_texto)
    print(
        "Planos estáticos:",
        ", ".join(planes_escritos),
    )
    print(
        "Turnos de conductores:",
        conductores["total_turnos"],
    )

    if errores:
        print("Avisos de validación:")
        for error in errores:
            print(" -", error)

    return indice


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--max-planes",
        type=int,
        default=5,
        help="Número de planes históricos estáticos a generar.",
    )
    args = parser.parse_args()

    generar(max_planes=max(1, args.max_planes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
