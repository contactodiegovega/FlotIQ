# FlotIQ

**Predicción de precios eléctricos y planificación de recargas para flotas VTC.**

FlotIQ combina machine learning, optimización matemática y una interfaz web para responder una pregunta operativa: **cuándo debe cargar cada vehículo para reducir el coste eléctrico sin romper las restricciones de la flota**.

> Proyecto final del Bootcamp de Data Science de Upgrade Hub. Los turnos, baterías y operaciones futuras son simulaciones: no son telemetría real ni ahorros demostrados.

## Demo

El dashboard funciona en **modo demostración** sin depender del backend:

- Carga en el primer render un snapshot real de la última planificación generada (`frontend/src/data/demoPlan.json`).
- Permite consultar planes históricos estáticos (`frontend/public/demo/planes/`).
- Ofrece escenarios precalculados con el motor real de PuLP/CBC (`frontend/public/demo/escenarios/`).
- Si el backend está disponible, intenta actualizar los datos en segundo plano con un timeout corto y, si falla, conserva el snapshot.

La demo no oculta la naturaleza de los datos: el propio dashboard muestra un aviso de entorno de demostración y distingue entre plan factible, estado del solver y ausencia de optimalidad certificada.

## Stack

| Capa | Tecnología |
| --- | --- |
| Datos y ML | Python, Pandas, Scikit-learn, XGBoost |
| Optimización | PuLP + CBC |
| Backend | FastAPI, SQLAlchemy, PostgreSQL |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Automatización | GitHub Actions |

La flota simulada tiene **50 vehículos, 80 conductores y 20 cargadores**, con 150 kW de potencia conjunta y planes a 48 horas.

## Datos y métricas

El pipeline usa precios históricos de **OMIE** y variables temporales, con retardos de 72 y 168 horas.

Métricas versionadas en `models/metricas_escenarios.json` (test: 2026-07-02 a 2026-09-30):

| Modelo | MAE validación (€/MWh) | MAE test (€/MWh) |
| --- | ---: | ---: |
| Baseline semanal | — | 27,658 |
| Ridge | 21,355 | 30,882 |
| Random Forest | 20,334 | 44,173 |
| XGBoost | 20,254 | 41,480 |

El modelo de HistGradientBoosting que usa el pipeline diario se evalúa en `notebooks/03_modelos_prediccion.ipynb`. Las cifras no se inventan ni se redondean a la baja: si una métrica no está en un artefacto versionado, el README no la afirma.

## Arranque local

**Backend** (desde la raíz):

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

API y documentación interactiva:

- `http://localhost:8000/`
- `http://localhost:8000/docs`

**Frontend** (otra terminal):

```powershell
cd frontend
npm ci
npm run dev
```

Abrir `http://localhost:3000/dashboard`.

Next.js redirige `/api/*` al backend mediante un rewrite. El destino se configura con `FLOTIQ_API_ORIGIN`:

```powershell
$env:FLOTIQ_API_ORIGIN="http://127.0.0.1:8000"
npm run dev
```

### Variables de entorno

Copia `.env.example` y completa lo necesario:

- `DATABASE_URL`: PostgreSQL para las funciones que consultan conductores reales. Sin ella, esos endpoints responden 503 y el dashboard usa turnos estáticos.
- `OMIE_BASE_URL`: origen de los precios OMIE.
- `FLOTIQ_API_ORIGIN` (solo frontend): URL del backend para el rewrite de `/api/*`.

## Snapshots de demostración

El portfolio no necesita Render encendido ni la actualización diaria. Los snapshots se regeneran manualmente cuando se quiera refrescar la demo:

```powershell
.\.venv\Scripts\python.exe scripts\generar_snapshot_demo.py --max-planes 5
.\.venv\Scripts\python.exe scripts\generar_escenarios_demo.py
```

El primer script reutiliza el backend real para exportar:

- `frontend/src/data/demoPlan.json` (import estático, sin red).
- `frontend/public/demo/plan.json` e `index.json`.
- `frontend/public/demo/planes/<fecha>.json`.
- `frontend/public/demo/conductores/` (turnos proyectados desde una semana histórica).

El segundo calcula escenarios representativos con `backend.api_escenarios.simular` y los guarda en `frontend/public/demo/escenarios/`. No modifica restricciones, factibilidad ni costes.

Los turnos de conductores son **proyecciones históricas**, no turnos futuros confirmados.

## Automatización diaria

`.github/workflows/flotiq-diario.yml` se ejecuta a las 10:17 (Europe/Madrid) y también admite ejecución manual.

Comportamiento importante:

- Si falta el estado de continuidad de baterías del día, el workflow **avisa y omite la generación** en lugar de fallar permanentemente. Un fallo diario no debe romper la cadena de ejecuciones.
- Los snapshots de la demo **no se regeneran en cada ejecución programada**. Para hacerlo, lanzar el workflow manualmente con `actualizar_demo=true`.
- La entrada manual `fecha` permite relanzar una fecha concreta (`YYYY-MM-DD`).
- Solo se publican archivos si hay cambios reales.

### Reconstruir una cadena rota

La continuidad se apoya en `estado_baterias_<día siguiente>.json`. Si la cadena se rompe:

1. Localiza la última fecha con estado disponible.
2. Lanza el workflow manualmente con la fecha inmediatamente posterior.
3. Repite avanzando día a día hasta hoy.

No se rellenan estados con datos inventados: si falta un estado, el workflow se detiene de forma controlada.

## Calidad

```powershell
# Backend
.\.venv\Scripts\python.exe -m pytest -q tests

# Frontend
cd frontend
npm run lint
npm run build
```

Los tests validan la integridad de los snapshots (50 vehículos, 48 horas, 2.400 registros, sumas de energía y coste) y que la caché de escenarios evita repetir optimizaciones idénticas.

## Despliegue

### Backend en Render

- Repositorio: raíz del proyecto.
- Build: `pip install -r requirements-render.txt`.
- Start: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`.
- Variables: `DATABASE_URL` y, si aplica, `OMIE_BASE_URL`.
- El plan gratuito puede hibernar; el dashboard no depende de él para mostrar la demo.

### Frontend en Vercel

- Root directory: `frontend`.
- Build: `npm run build`.
- Variable `FLOTIQ_API_ORIGIN=https://<tu-servicio>.onrender.com` configurada **antes del build** (el rewrite se evalúa con esa variable).
- El dashboard renderiza el snapshot estático aunque el backend esté dormido o caído.

No se incluye una URL pública inventada: sustituye `<tu-servicio>` por el servicio real al desplegar.

## Estructura

```text
backend/               API FastAPI, pipeline, ML y optimización
frontend/              Next.js: dashboard, componentes y snapshots
data/processed/        Planes, precios, operaciones y estados versionados
models/                Modelos entrenados y métricas
notebooks/             EDA y experimentación
scripts/               Generadores de snapshots y escenarios demo
tests/                 Integridad de snapshots y caché
```

## Limitaciones

- El precio mayorista de OMIE no equivale al precio final facturado.
- Las asignaciones de cargador, turnos y baterías son simulaciones.
- La optimalidad no está certificada en todos los planes: se muestra el estado real del solver.
- El backend en frío puede tardar; la demo estática está pensada precisamente para evitar esa dependencia.
