"use client";

import { useEffect, useMemo, useState } from "react";

const API = "";

type Modelo = "baseline" | "hgb" | "ridge" | "rf" | "xgb";
type DiaDemanda = "primero" | "segundo" | "ambos";

type Respuesta = {
  cambio_demanda_pct: number;
  resumen: {
    fecha_consulta: string;
    inicio: string;
    fin_exclusivo: string;
    vehiculos: number;
    horas: number;
    coste_estimado_eur: number;
    energia_red_kwh: number;
    estado_solver: string;
    factibilidad_validada: boolean;
    optimalidad_certificada: boolean;
    continuidad: {
      fecha: string;
      soc_medio_pct: number;
      soc_minimo_pct: number;
    } | null;
  };
  precios: {
    registros: {
      fecha_local: string;
      precio_predicho_eur_mwh: number;
    }[];
  };
  flota: {
    registros: {
      fecha_local: string;
      energia_red_kwh: number;
      coste_estimado_eur: number;
      cargadores_ocupados: number;
      soc_medio_pct: number;
      soc_minimo_pct: number;
    }[];
  };
  calendario: {
    dias: string[];
    vehiculos: string[];
    cargadores: string[];
    registros: {
      vehicle_id: string;
      fecha_local: string;
      estado: "cargando" | "trabajando" | "disponible";
      cargador_id: string | null;
      energia_red_kwh: number;
      energia_consumida_kwh: number;
      soc_pct: number;
    }[];
    advertencia: string;
  };
};

type EscenarioDemo = {
  id: string;
  etiqueta: string;
  modelo: Modelo;
  nombre_modelo: string;
  dia_demanda: DiaDemanda;
  cambio_demanda_pct: number;
  coste_estimado_eur: number;
  energia_red_kwh: number;
  estado_solver: string;
  factibilidad_validada: boolean;
  optimalidad_certificada: boolean;
  archivo: string;
};

type Props = {
  fechaConsulta: string;
  planActivo: string;
  deshabilitado: boolean;
  onEstadoCalculo: (activo: boolean) => void;
  onRestablecer: () => void;
  onAplicar: (plan: Respuesta, descripcion: string) => void;
};

const nombres: Record<Modelo, string> = {
  baseline: "Baseline semanal",
  hgb: "HistGradientBoosting",
  ridge: "Ridge Regression",
  rf: "Random Forest",
  xgb: "XGBoost",
};

const nombreDia: Record<DiaDemanda, string> = {
  ambos: "Ambos días",
  primero: "Primer día",
  segundo: "Segundo día",
};

function porcentaje(valor: number) {
  return `${valor > 0 ? "+" : ""}${valor} %`;
}

export default function ControlesEscenario48h({
  fechaConsulta,
  planActivo,
  deshabilitado,
  onEstadoCalculo,
  onRestablecer,
  onAplicar,
}: Props) {
  const [modoDemo, setModoDemo] = useState(true);
  const [fechaEscenarios, setFechaEscenarios] = useState("");
  const [modelo, setModelo] = useState<Modelo>("hgb");
  const [diaDemanda, setDiaDemanda] = useState<DiaDemanda>("ambos");
  const [demanda, setDemanda] = useState(0);

  const [simulando, setSimulando] = useState(false);
  const [mensaje, setMensaje] = useState("");

  const [disponibles, setDisponibles] = useState<Modelo[]>([
    "hgb",
    "baseline",
  ]);

  const [escenariosDemo, setEscenariosDemo] = useState<
    EscenarioDemo[] | null
  >(null);

  // En modo live cargamos la lista de modelos del backend.
  // En modo demo los modelos salen del índice precalculado.

  useEffect(() => {
    if (modoDemo) return;

    const control = new AbortController();

    fetch(`${API}/api/escenarios/modelos`, {
      signal: AbortSignal.any([control.signal, AbortSignal.timeout(10000)]),
    })
      .then((respuesta) => respuesta.json())
      .then(
        (datos: {
          modelos?: {
            id: Modelo;
            disponible: boolean;
          }[];
        }) => {
          if (control.signal.aborted || !datos.modelos) {
            return;
          }

          const activos = datos.modelos
            .filter((m) => m.disponible)
            .map((m) => m.id);

          if (activos.length) {
            setDisponibles(activos);
          }
        }
      )
      .catch(() => {});

    return () => control.abort();
  }, [modoDemo]);

  // Índice de escenarios precalculados con el motor real.

  useEffect(() => {
    if (!modoDemo) {
      return;
    }

    const control = new AbortController();

    fetch("/demo/escenarios/index.json", {
      signal: AbortSignal.any([control.signal, AbortSignal.timeout(10000)]),
      cache: "force-cache",
    })
      .then(async (respuesta) => {
        if (!respuesta.ok) {
          throw new Error("Índice de escenarios no disponible");
        }

        return (await respuesta.json()) as {
          escenarios?: EscenarioDemo[];
          fecha_consulta: string;
        };
      })
      .then((datos) => {
        if (control.signal.aborted) return;

        const lista = datos.escenarios || [];
        setFechaEscenarios(datos.fecha_consulta);

        setEscenariosDemo(lista);

        if (lista.length) {
          const modelos = [
            ...new Set(lista.map((e) => e.modelo)),
          ] as Modelo[];

          setDisponibles(modelos);

          if (!modelos.includes("hgb")) {
            setModelo(modelos[0]);
          }
        }
      })
      .catch(() => {
        if (!control.signal.aborted) {
          setEscenariosDemo([]);
        }
      });

    return () => control.abort();
  }, [modoDemo]);

  const diasDemo = useMemo(() => {
    if (!modoDemo || !escenariosDemo) {
      return [] as DiaDemanda[];
    }

    return [
      ...new Set(
        escenariosDemo
          .filter((e) => e.modelo === modelo)
          .map((e) => e.dia_demanda)
      ),
    ] as DiaDemanda[];
  }, [modoDemo, escenariosDemo, modelo]);

  const diaEfectivo = useMemo(() => {
    if (!modoDemo || !diasDemo.length) {
      return diaDemanda;
    }

    if (diasDemo.includes(diaDemanda)) {
      return diaDemanda;
    }

    return diasDemo.includes("ambos")
      ? "ambos"
      : diasDemo[0];
  }, [modoDemo, diasDemo, diaDemanda]);

  const opcionesDemo = useMemo(() => {
    if (!modoDemo || !escenariosDemo) return [];

    return escenariosDemo
      .filter(
        (e) =>
          e.modelo === modelo && e.dia_demanda === diaEfectivo
      )
      .sort(
        (a, b) => a.cambio_demanda_pct - b.cambio_demanda_pct
      );
  }, [modoDemo, escenariosDemo, modelo, diaEfectivo]);

  // Combinación efectiva: si el valor elegido no existe en el
  // índice precalculado usamos el más cercano disponible.

  const demandaEfectiva = useMemo(() => {
    if (!modoDemo) return demanda;

    if (
      opcionesDemo.some(
        (e) => e.cambio_demanda_pct === demanda
      )
    ) {
      return demanda;
    }

    const cero = opcionesDemo.find(
      (e) => e.cambio_demanda_pct === 0
    );

    return cero?.cambio_demanda_pct ??
      opcionesDemo[0]?.cambio_demanda_pct ??
      demanda;
  }, [modoDemo, opcionesDemo, demanda]);

  // En modo live el límite lo valida el optimizador al ejecutar.
  // No consultamos /limite-demanda automáticamente: ese cálculo
  // puede encadenar varias optimizaciones y tardar minutos.

  const maximo = 50;

  async function aplicar() {
    if (!fechaConsulta || simulando || deshabilitado) {
      return;
    }

    setSimulando(true);
    onEstadoCalculo(true);
    setMensaje("");

    try {
      if (modoDemo) {
        if (fechaConsulta !== fechaEscenarios) {
          setMensaje(`Los escenarios precalculados corresponden a ${fechaEscenarios}, no a la fecha seleccionada.`);
          return;
        }
        const escenario = escenariosDemo?.find(
          (e) =>
            e.modelo === modelo &&
            e.dia_demanda === diaEfectivo &&
            e.cambio_demanda_pct === demandaEfectiva
        );

        if (!escenario) {
          setMensaje(
            "Este escenario no está precalculado en la demostración. " +
              "Selecciona una combinación disponible."
          );
          return;
        }

        const respuesta = await fetch(escenario.archivo, {
          cache: "force-cache",
          signal: AbortSignal.timeout(10000),
        });

        if (!respuesta.ok) {
          throw new Error("Escenario estático no disponible");
        }

        const plan = (await respuesta.json()) as Respuesta;

        onAplicar(plan, escenario.etiqueta);
        return;
      }

      const respuesta = await fetch(
        `${API}/api/escenarios/simular`,
        {
          method: "POST",
          signal: AbortSignal.timeout(120000),
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            fecha_consulta: fechaConsulta,
            modelo,
            cambio_demanda_pct: demanda,
            dia_demanda: diaDemanda,
          }),
        }
      );

      if (!respuesta.ok) {
        throw new Error("Simulación no disponible");
      }

      const plan = (await respuesta.json()) as Respuesta;

      const aplicado = plan.cambio_demanda_pct;
      setDemanda(aplicado);

      onAplicar(
        plan,
        `Cálculo en directo · ${nombres[modelo]} · ${nombreDia[diaDemanda]} · ` +
          `${porcentaje(aplicado)} demanda`
      );
    } catch {
      // Nunca sustituir un plan correcto por un escenario
      // que no se ha podido calcular.

      setMensaje(
        "No se ha podido completar esta simulación. " +
          "La planificación anterior se conserva."
      );
    } finally {
      setSimulando(false);
      onEstadoCalculo(false);
    }
  }

  const bloqueado =
    deshabilitado ||
    simulando ||
    (modoDemo && escenariosDemo !== null && !opcionesDemo.length);

  return (
    <section id="simulador" className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
      <label className="mb-4 block text-sm font-semibold text-slate-700">
        Modo del simulador
        <select value={modoDemo ? "demo" : "directo"} disabled={simulando} onChange={(e) => { setModoDemo(e.target.value === "demo"); setMensaje(""); }} className="ml-3 rounded-xl border border-slate-200 bg-white px-3 py-2">
          <option value="demo">Demostración precalculada</option>
          <option value="directo">Cálculo en directo</option>
        </select>
      </label>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">
            Simulador de escenarios
          </h2>

          <p className="mt-1 text-sm text-slate-500">
            {modoDemo
              ? "Escenarios precalculados con el motor real de FLOTIQ."
              : "Ajusta la actividad y el modelo; el optimizador validará la factibilidad."}
          </p>
        </div>

        <button
          type="button"
          disabled={simulando}
          onClick={() => {
            setDemanda(0);
            setMensaje("");
            onRestablecer();
          }}
          className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          Restablecer plan
        </button>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <label className="text-sm font-semibold text-slate-700">
          Modelo de precios

          <select
            value={modelo}
            disabled={simulando}
            onChange={(e) =>
              setModelo(e.target.value as Modelo)
            }
            className="mt-2 block w-full rounded-xl border border-slate-200 bg-white px-3 py-3 font-normal"
          >
            {disponibles.map((id) => (
              <option key={id} value={id}>
                {nombres[id]}
              </option>
            ))}
          </select>
        </label>

        <label className="text-sm font-semibold text-slate-700">
          Aplicar el cambio a

          <select
            value={diaEfectivo}
            disabled={simulando}
            onChange={(e) =>
              setDiaDemanda(e.target.value as DiaDemanda)
            }
            className="mt-2 block w-full rounded-xl border border-slate-200 bg-white px-3 py-3 font-normal"
          >
            {(modoDemo && diasDemo.length
              ? diasDemo
              : (["ambos", "primero", "segundo"] as DiaDemanda[])
            ).map((dia) => (
              <option key={dia} value={dia}>
                {nombreDia[dia]}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="mt-5 rounded-xl bg-violet-50 p-5">
        <div className="flex items-center justify-between gap-3">
          <label
            htmlFor="demanda-flotiq"
            className="text-sm font-semibold text-violet-950"
          >
            Variación de demanda
          </label>

          <span className="text-xl font-bold tabular-nums text-violet-950">
            {porcentaje(demandaEfectiva)}
          </span>
        </div>

        {modoDemo ? (
          <select
            id="demanda-flotiq"
            value={demandaEfectiva}
            disabled={bloqueado}
            onChange={(e) =>
              setDemanda(Number(e.target.value))
            }
            className="mt-4 w-full rounded-xl border border-violet-200 bg-white px-3 py-3 text-sm disabled:opacity-50"
          >
            {opcionesDemo.map((escenario) => (
              <option
                key={escenario.id}
                value={escenario.cambio_demanda_pct}
              >
                {porcentaje(escenario.cambio_demanda_pct)} ·{" "}
                {escenario.coste_estimado_eur.toLocaleString(
                  "es-ES",
                  {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  }
                )}{" "}
                €
              </option>
            ))}
          </select>
        ) : (
          <input
            id="demanda-flotiq"
            type="range"
            min={-30}
            max={maximo}
            step={1}
            value={demanda}
            onChange={(e) =>
              setDemanda(Number(e.target.value))
            }
            disabled={bloqueado}
            className="mt-4 w-full accent-violet-600 disabled:opacity-50"
          />
        )}

        <div className="mt-2 flex flex-wrap justify-between gap-2 text-xs text-violet-700">
          <span>
            {modoDemo
              ? "Resultados estáticos generados con PuLP/CBC"
              : "Rango permitido: −30 % a +50 %"}
          </span>

          <span>
            {modoDemo
              ? escenariosDemo === null
                ? "Cargando escenarios…"
                : `${opcionesDemo.length} escenarios disponibles`
              : "El backend valida la factibilidad al ejecutar"}
          </span>
        </div>
      </div>

      {modoDemo && (
        <p className="mt-2 text-xs leading-5 text-slate-500">
          El modo demostración no ejecuta el optimizador en caliente:
          usa combinaciones precalculadas con las mismas restricciones.
          Para explorar cualquier valor con el motor en vivo, arranca
          el backend local o reactiva Render.
        </p>
      )}

      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={bloqueado}
          onClick={aplicar}
          className="rounded-xl bg-violet-600 px-5 py-3 text-sm font-semibold text-white hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {simulando
            ? modoDemo ? "Cargando escenario…" : "Calculando en directo (máximo 2 minutos)…"
            : "Aplicar simulación"}
        </button>

        <span className="text-xs text-slate-500">
          {planActivo}
        </span>
      </div>

      {mensaje && (
        <p className="mt-3 text-xs text-slate-500">
          {mensaje}
        </p>
      )}
    </section>
  );
}
