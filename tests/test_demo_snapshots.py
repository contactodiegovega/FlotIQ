"""Comprobaciones de integridad de los snapshots de demostración.

No ejecutan el optimizador: validan que los JSON versionados que usa el
portfolio son coherentes y que la caché de escenarios evita repetir
simulaciones idénticas.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend import api_escenarios

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "frontend" / "public" / "demo"
DATA = ROOT / "frontend" / "src" / "data"


def _json(ruta: Path) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


def test_plan_principal_es_completo() -> None:
    plan = _json(DATA / "demoPlan.json")
    resumen = plan["resumen"]
    calendario = plan["calendario"]

    assert resumen["vehiculos"] == 50
    assert resumen["horas"] == 48
    assert resumen["factibilidad_validada"] is True
    assert len(plan["precios"]) == 48
    assert len(plan["flota"]) == 48
    assert len(calendario["vehiculos"]) == 50
    assert len(calendario["dias"]) == 2
    assert len(calendario["registros"]) == 50 * 48

    energia = sum(fila["energia_red_kwh"] for fila in plan["flota"])
    coste = sum(fila["coste_estimado_eur"] for fila in plan["flota"])

    assert energia == pytest.approx(resumen["energia_red_kwh"], abs=0.5)
    assert coste == pytest.approx(resumen["coste_estimado_eur"], abs=0.5)

    claves = {
        (registro["vehicle_id"], registro["fecha_local"])
        for registro in calendario["registros"]
    }

    assert len(claves) == len(calendario["registros"])


def test_indice_y_planes_estaticos_coinciden() -> None:
    indice = _json(DEMO / "index.json")
    fechas = indice["fechas_disponibles"]

    assert indice["plan_principal"] == fechas[0]
    assert len(fechas) == len(indice["planes"])

    for entrada in indice["planes"]:
        archivo = ROOT / "frontend" / "public" / entrada[
            "archivo"
        ].lstrip("/")

        assert archivo.is_file(), archivo

        plan = _json(archivo)

        assert plan["resumen"]["vehiculos"] == 50
        assert len(plan["calendario"]["registros"]) == 50 * 48


def test_escenarios_precalculados_validos() -> None:
    indice = _json(DEMO / "escenarios" / "index.json")
    escenarios = indice["escenarios"]

    assert escenarios
    assert len({e["id"] for e in escenarios}) == len(escenarios)

    for entrada in escenarios:
        archivo = ROOT / "frontend" / "public" / entrada[
            "archivo"
        ].lstrip("/")

        assert archivo.is_file(), archivo

        plan = _json(archivo)

        assert plan["resumen"]["factibilidad_validada"] is True
        assert plan["resumen"]["coste_estimado_eur"] > 0
        assert len(plan["calendario"]["registros"]) == 50 * 48
        assert plan["demo_escenario"]["id"] == entrada["id"]


def test_turnos_por_fecha_existen() -> None:
    indice = _json(DEMO / "conductores" / "index.json")

    assert indice["fechas"]

    for ruta in indice["fechas"].values():
        archivo = ROOT / "frontend" / "public" / ruta
        assert archivo.is_file(), archivo

        turnos = _json(archivo)

        assert turnos["total_turnos"] > 0
        assert len(turnos["turnos"]) == turnos["total_turnos"]


def test_cache_de_escenarios_evita_recalcular(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llamadas: list[tuple] = []

    def falso(solicitud):
        llamadas.append(
            (
                solicitud.fecha_consulta,
                solicitud.modelo,
                solicitud.cambio_demanda_pct,
                solicitud.dia_demanda,
            )
        )
        return {"resumen": {"coste_estimado_eur": 1.0}}

    api_escenarios._simular_cacheado.cache_clear()
    monkeypatch.setattr(api_escenarios, "_simular_impl", falso)

    try:
        primero = api_escenarios._simular_cacheado(
            "2026-11-30", "hgb", 0, "ambos"
        )
        segundo = api_escenarios._simular_cacheado(
            "2026-11-30", "hgb", 0, "ambos"
        )

        assert primero is segundo
        assert len(llamadas) == 1

        api_escenarios._simular_cacheado(
            "2026-11-30", "hgb", 10, "ambos"
        )

        assert len(llamadas) == 2
    finally:
        api_escenarios._simular_cacheado.cache_clear()
