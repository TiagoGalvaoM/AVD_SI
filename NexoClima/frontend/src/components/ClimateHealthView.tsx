import { useMemo, useState } from 'react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Info, RefreshCw } from 'lucide-react';
import type {
  ClimateHealthAnalysis,
  Disease,
  ModelHorizon,
  ModelVariant,
  ProjectionPoint,
  Scenario,
  SeasonalPoint,
} from '../types/climateHealth';
import {
  C,
  ChartTooltip,
  Legend,
  Panel,
  RiskBadge,
  Segmented,
  StatTile,
  TooltipRow,
  axisProps,
  fmt,
  fmtCompact,
  fmtDate,
  fmtPct,
  fmtWeekRange,
  gridProps,
} from './charts/kit';
import { useClimateHealth } from '../hooks/useClimateHealth';
import { ForecastLogPanel } from './ForecastLogPanel';
import './ClimateHealth.css';

const MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const MONTH_START_DAY = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
/** mês do dia central da semana do ano w (semanas contadas a partir de 1º/jan, como no backend) */
const weekToMonth = (w: number) => {
  const day = (w - 1) * 7 + 3;
  return MONTHS[MONTH_START_DAY.filter((d) => d <= day).length - 1];
};
/** primeira semana de cada mês: ticks sem repetição */
const MONTH_TICKS = MONTH_START_DAY.map((d) => Math.floor(d / 7) + 1);
const SCENARIO_LABEL: Record<Scenario, string> = {
  seco: 'Chuva abaixo do normal',
  normal: 'Chuva normal / prevista',
  chuvoso: 'Chuva acima do normal',
};

type Range = '2' | '5' | 'all';

// ======================================================================= view
export const ClimateHealthView = () => {
  const [disease, setDisease] = useState<Disease>('dengue');
  const [range, setRange] = useState<Range>('5');
  const { data, loading, error, refresh } = useClimateHealth(disease);

  return (
    <div className="ch-view">
      <div className="ch-toolbar">
        <Segmented<Disease>
          ariaLabel="Doença"
          value={disease}
          onChange={setDisease}
          options={[
            { value: 'dengue', label: 'Dengue' },
            { value: 'chikungunya', label: 'Chikungunya' },
            { value: 'zika', label: 'Zika' },
            { value: 'leptospirose', label: 'Leptospirose' },
          ]}
        />
        <div className="ch-toolbar-meta">
          {data && (
            <span>
              Casos até SE de {fmtDate(data.coverage.last_week, { day: '2-digit', month: '2-digit', year: 'numeric' })} ·
              chuva até {fmtDate(data.coverage.rain_last_day)}
            </span>
          )}
          <button className="ghost-button" onClick={refresh} disabled={loading} title="Recalcular análise">
            <RefreshCw size={14} className={loading ? 'spin' : ''} /> Recalcular
          </button>
        </div>
      </div>

      {error && !data && <div className="ch-error">Não foi possível carregar a análise: {error}</div>}
      {!data && loading && <div className="ch-skeleton">Calculando análise clima × casos…</div>}

      {data && (
        <div className={`ch-content ${loading ? 'is-refreshing' : ''}`}>
          <KeyFigures data={data} />
          <Insights data={data} />
          {data.projection ? (
            <ProjectionPanel data={data} />
          ) : (
            <div className="ch-note">
              <Info size={16} /> A série de {data.label.toLowerCase()} termina em{' '}
              {fmtDate(data.coverage.last_week, { month: 'long', year: 'numeric' })}; sem dados recentes, a projeção fica
              desativada. A análise histórica abaixo continua válida.
            </div>
          )}
          <HistoryPanel data={data} range={range} setRange={setRange} />
          <div className="ch-grid-2">
            <LagPanel data={data} />
            <ModelPanel data={data} />
          </div>
          {data.projection && <ForecastLogPanel data={data} />}
          <SeasonalPanel data={data} />
          <MethodPanel data={data} />
        </div>
      )}
    </div>
  );
};

// ================================================================ indicadores
function KeyFigures({ data }: { data: ClimateHealthAnalysis }) {
  const observed = data.series.filter((s) => s.cases != null);
  const last = observed[observed.length - 1];
  const prev4 = observed.slice(-5, -1).map((s) => s.cases ?? 0);
  const prevMean = prev4.reduce((a, b) => a + b, 0) / Math.max(prev4.length, 1);
  const change = prevMean > 0 && last?.cases != null ? ((last.cases - prevMean) / prevMean) * 100 : null;

  // Chuva das últimas 4 semanas completas vs. mediana histórica das mesmas semanas
  const rainWeeks = data.series.filter((s) => s.rain_mm != null).slice(-4);
  const rain4 = rainWeeks.reduce((a, s) => a + (s.rain_mm ?? 0), 0);
  const seasonal = new Map(data.seasonal_profile.map((p) => [p.week, p]));
  const woy = (iso: string) => {
    const d = new Date(`${iso}T12:00:00`);
    const start = new Date(d.getFullYear(), 0, 1);
    return Math.min(53, Math.floor((d.getTime() - start.getTime()) / 864e5 / 7) + 1);
  };
  const normal4 = rainWeeks.reduce((a, s) => a + (seasonal.get(woy(s.week_start))?.rain_median ?? 0), 0);
  const rainPct = normal4 > 0 ? (rain4 / normal4) * 100 : null;

  const climateMode = data.model.mode === 'climate_driven';
  const normalProj = data.projection?.scenarios.normal ?? [];
  const p4 = climateMode ? normalProj[normalProj.length - 1] : normalProj[3];
  const nextRain = data.projection?.rain_weeks.slice(0, 2) ?? [];
  const known = nextRain.reduce((a, w) => a + (w.known_rain_mm ?? 0), 0);
  const knownDays = nextRain.reduce((a, w) => a + w.known_days, 0);

  return (
    <div className="stat-row">
      <StatTile
        label={`${data.label} · ${climateMode ? 'notificações na última SE consolidada' : 'casos estimados na última SE'}`}
        value={fmt(last?.cases)}
        detail={
          <>
            {last && fmtWeekRange(last.week_start)}
            {change != null && (
              <span className={change > 0 ? 'delta up' : 'delta down'}>
                {' '}
                · {fmtPct(change)} vs. média das 4 anteriores
              </span>
            )}
          </>
        }
      />
      <StatTile
        label={climateMode ? 'Estimativa pela chuva · próxima semana' : 'Projeção para daqui a 4 semanas'}
        value={p4 ? fmt(p4.cases) : '—'}
        unit={p4 ? (climateMode ? 'notif./sem.' : 'casos/sem.') : undefined}
        detail={
          p4
            ? climateMode
              ? `${fmtWeekRange(p4.week_start)} · faixa ${fmt(p4.lower)}–${fmt(p4.upper)} · ${fmt(p4.risk_window_sum)} nas últimas 4 sem.`
              : `faixa provável ${fmt(p4.lower)}–${fmt(p4.upper)} · ${fmtWeekRange(p4.week_start)}`
            : 'sem dados recentes'
        }
      >
        {p4 && <RiskBadge level={p4.risk} size="sm" />}
      </StatTile>
      <StatTile
        label="Chuva nas últimas 4 semanas"
        value={fmt(rain4)}
        unit="mm"
        detail={rainPct != null ? `${fmt(rainPct)}% do normal para a época` : undefined}
      />
      <StatTile
        label="Defasagem chuva → casos"
        value={data.best_lag.lag_weeks === 0 ? 'mesma sem.' : `${data.best_lag.lag_weeks}`}
        unit={data.best_lag.lag_weeks === 0 ? undefined : data.best_lag.lag_weeks === 1 ? 'semana' : 'semanas'}
        detail={`correlação ρ = ${data.best_lag.rho.toFixed(2).replace('.', ',')} · chuva prevista: ${fmt(known)} mm em ${knownDays} dias`}
      />
    </div>
  );
}

function Insights({ data }: { data: ClimateHealthAnalysis }) {
  return (
    <section className="insights" aria-label="Leitura da análise">
      <h3>
        <Info size={16} /> O que os dados dizem
      </h3>
      <ul>
        {data.summary.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ul>
    </section>
  );
}

// ================================================================ projeção
function ProjectionPanel({ data }: { data: ClimateHealthAnalysis }) {
  const proj = data.projection!;
  const normal = proj.scenarios.normal;
  const scenariosDiffer = normal.some((p, i) => {
    const s = proj.scenarios.seco[i].cases;
    const w = proj.scenarios.chuvoso[i].cases;
    return Math.abs(w - s) / Math.max(p.cases, 1) > 0.03;
  });

  const rows = useMemo(() => {
    const observed = data.series.filter((s) => s.cases != null).slice(-26);
    const last = observed[observed.length - 1];
    const byWeek = new Map(normal.map((p) => [p.week_start, p]));
    const endemic = (p?: ProjectionPoint) => (p ? { q2: p.endemic_q2, q3: p.endemic_q3 } : {});
    const out: Record<string, unknown>[] = observed.map((s) => ({
      week: s.week_start,
      observed: s.cases,
      nowcast: s.cases_lower != null && s.cases_upper != null ? [s.cases_lower, s.cases_upper] : null,
    }));
    // conecta a projeção ao último observado
    out[out.length - 1] = { ...out[out.length - 1], central: last.cases, seco: last.cases, chuvoso: last.cases };
    normal.forEach((p, i) => {
      out.push({
        week: p.week_start,
        central: p.cases,
        band: [p.lower, p.upper],
        seco: proj.scenarios.seco[i].cases,
        chuvoso: proj.scenarios.chuvoso[i].cases,
        ...endemic(byWeek.get(p.week_start)),
      });
    });
    // canal endêmico também para as semanas observadas (mesma semana do ano)
    return out;
  }, [data, normal, proj]);

  const rainRows = useMemo(() => {
    const seasonal = new Map(data.seasonal_profile.map((p) => [p.week, p.rain_median]));
    const woy = (iso: string) => {
      const d = new Date(`${iso}T12:00:00`);
      return Math.min(53, Math.floor((d.getTime() - new Date(d.getFullYear(), 0, 1).getTime()) / 864e5 / 7) + 1);
    };
    const past = data.series
      .filter((s) => s.cases != null)
      .slice(-26)
      .map((s) => ({ week: s.week_start, observed: s.rain_mm, normal: seasonal.get(woy(s.week_start)) ?? null }));
    const future = proj.rain_weeks.map((w) => {
      const clim = w.climatology_mm?.normal ?? 0;
      const unknown = (clim * (7 - w.known_days)) / 7;
      const obs = w.observed_days > 0 ? w.observed_rain_mm : null;
      const fc = w.known_days > w.observed_days ? Math.round(((w.known_rain_mm ?? 0) - (obs ?? 0)) * 10) / 10 : null;
      return {
        week: w.week_start,
        observed: obs,
        forecast: fc,
        climatology: w.known_days < 7 ? Math.round(unknown * 10) / 10 : null,
        knownDays: w.known_days - w.observed_days,
        normal: seasonal.get(woy(w.week_start)) ?? null,
      };
    });
    return [...past, ...future];
  }, [data, proj]);

  const climateMode = proj.mode === 'climate_driven';
  const legend = [
    { label: data.cases_label, color: C.cases, kind: 'line' as const },
    { label: climateMode ? 'Estimativa pela chuva' : 'Projeção', color: C.cases, kind: 'dashed' as const },
    { label: 'Faixa provável (80%)', color: C.cases, kind: 'band' as const },
    ...(scenariosDiffer
      ? [
          { label: SCENARIO_LABEL.seco, color: C.rainDry, kind: 'line' as const },
          { label: SCENARIO_LABEL.chuvoso, color: C.rainWet, kind: 'line' as const },
        ]
      : []),
    { label: 'Limite do canal endêmico (Q3)', color: C.reference, kind: 'dashed' as const },
  ];

  return (
    <Panel
      title={
        climateMode
          ? 'Notificações estimadas pela chuva: semanas sem dado do SINAN e a próxima'
          : 'Projeção de casos para as próximas 8 semanas'
      }
      subtitle={
        climateMode ? (
          <>
            O SINAN publica com ~2 meses de atraso: há dados consolidados até a SE de {fmtDate(proj.origin_week)}. Daí em
            diante, as notificações são estimadas só pela sazonalidade e pela chuva observada (ERA5) e prevista
            (Open-Meteo, 16 dias). O nível de risco usa a soma de {proj.risk_window} semanas, porque contagens semanais
            pequenas oscilam muito.
          </>
        ) : (
          <>
            Últimas 26 semanas observadas e projeção a partir da SE de {fmtDate(proj.origin_week)}.{' '}
            {data.model.uses_rain
              ? 'O modelo usa a chuva observada e prevista (Open-Meteo, 16 dias) e a climatologia para o restante.'
              : 'O modelo usa tendência recente e sazonalidade (a chuva não melhorou a previsão desta doença).'}
            {data.model.uses_rain && !scenariosDiffer && (
              <> Fora do período de transmissão (fev–jun), os cenários de chuva coincidem.</>
            )}
          </>
        )
      }
      className="full"
    >
      <Legend items={legend} />
      <ResponsiveContainer width="100%" height={300}>
        <ComposedChart data={rows} syncId="proj" margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="week" {...axisProps} tickFormatter={(v) => fmtDate(v)} minTickGap={24} />
          <YAxis {...axisProps} width={48} tickFormatter={fmtCompact} />
          <Tooltip cursor={{ stroke: C.axis }} content={<ProjectionTooltip />} />
          <ReferenceLine x={proj.origin_week} stroke={C.inkMuted} label={{ value: climateMode ? 'último dado SINAN' : 'última SE', fill: C.inkSecondary, fontSize: 11, position: 'insideTopRight' }} />
          <Area dataKey="band" stroke="none" fill={C.cases} fillOpacity={0.16} isAnimationActive={false} />
          <Line dataKey="q3" stroke={C.reference} strokeWidth={1.5} strokeDasharray="2 4" dot={false} isAnimationActive={false} />
          {scenariosDiffer && (
            <>
              <Line dataKey="seco" stroke={C.rainDry} strokeWidth={2} dot={false} isAnimationActive={false} />
              <Line dataKey="chuvoso" stroke={C.rainWet} strokeWidth={2} dot={false} isAnimationActive={false} />
            </>
          )}
          <Line dataKey="observed" stroke={C.cases} strokeWidth={2} dot={false} isAnimationActive={false} />
          <Line
            dataKey="central"
            stroke={C.cases}
            strokeWidth={2}
            strokeDasharray="6 4"
            dot={{ r: 3, fill: C.cases, stroke: C.surface, strokeWidth: 2 }}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>

      <h4 className="sub-chart-title">Chuva semanal em Recife (mm)</h4>
      <Legend
        items={[
          { label: 'Observada (ERA5)', color: C.rain, kind: 'bar' },
          { label: 'Prevista (Open-Meteo)', color: C.rainNormal, kind: 'bar' },
          { label: 'Dias sem previsão (climatologia)', color: C.rainDry, kind: 'bar' },
          { label: 'Mediana histórica da semana', color: C.reference, kind: 'dashed' },
        ]}
      />
      <ResponsiveContainer width="100%" height={150}>
        <ComposedChart data={rainRows} syncId="proj" margin={{ top: 4, right: 16, bottom: 0, left: 0 }} barCategoryGap={2}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="week" {...axisProps} tickFormatter={(v) => fmtDate(v)} minTickGap={24} />
          <YAxis {...axisProps} width={48} />
          <Tooltip cursor={{ fill: 'rgba(148,163,184,0.08)' }} content={<RainTooltip />} />
          <ReferenceLine x={proj.origin_week} stroke={C.inkMuted} />
          <Bar dataKey="observed" stackId="r" fill={C.rain} maxBarSize={18} radius={[3, 3, 0, 0]} isAnimationActive={false} />
          <Bar dataKey="forecast" stackId="r" fill={C.rainNormal} maxBarSize={18} isAnimationActive={false} />
          <Bar dataKey="climatology" stackId="r" fill={C.rainDry} fillOpacity={0.55} maxBarSize={18} radius={[3, 3, 0, 0]} isAnimationActive={false} />
          <Line dataKey="normal" stroke={C.reference} strokeWidth={1.5} strokeDasharray="2 4" dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>

      <ProjectionTable proj={data.projection!} showScenarios={scenariosDiffer} casesLabel={climateMode ? 'Notificações estimadas' : 'Casos projetados'} />
    </Panel>
  );
}

const ProjectionTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  const rows: TooltipRow[] = [];
  if (p.observed != null) rows.push({ key: 'o', label: 'casos', value: fmt(p.observed), color: C.cases });
  if (p.nowcast) rows.push({ key: 'n', label: 'intervalo do nowcast', value: `${fmt(p.nowcast[0])}–${fmt(p.nowcast[1])}`, color: C.cases, band: true });
  if (p.band) {
    rows.push({ key: 'c', label: 'estimativa (chuva normal/prevista)', value: fmt(p.central), color: C.cases, dashed: true });
    rows.push({ key: 'b', label: 'faixa provável', value: `${fmt(p.band[0])}–${fmt(p.band[1])}`, color: C.cases, band: true });
  }
  if (p.band && p.seco !== p.chuvoso) {
    rows.push({ key: 's', label: 'se chover abaixo do normal', value: fmt(p.seco), color: C.rainDry });
    rows.push({ key: 'w', label: 'se chover acima do normal', value: fmt(p.chuvoso), color: C.rainWet });
  }
  if (p.q3 != null) rows.push({ key: 'q', label: 'limite do canal endêmico', value: fmt(p.q3), color: C.reference, dashed: true });
  return <ChartTooltip title={`Semana ${fmtWeekRange(label)}`} rows={rows} />;
};

const RainTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  const rows: TooltipRow[] = [];
  if (p.observed != null) rows.push({ key: 'o', label: 'chuva observada', value: `${fmt(p.observed, 1)} mm`, color: C.rain });
  if (p.forecast != null) rows.push({ key: 'f', label: `prevista (${p.knownDays} dias)`, value: `${fmt(p.forecast, 1)} mm`, color: C.rainNormal });
  if (p.climatology != null) rows.push({ key: 'c', label: 'climatologia p/ dias restantes', value: `${fmt(p.climatology, 1)} mm`, color: C.rainDry });
  if (p.normal != null) rows.push({ key: 'n', label: 'mediana histórica', value: `${fmt(p.normal, 1)} mm`, color: C.reference, dashed: true });
  return <ChartTooltip title={`Semana ${fmtWeekRange(label)}`} rows={rows} />;
};

function ProjectionTable({
  proj,
  showScenarios,
  casesLabel,
}: {
  proj: NonNullable<ClimateHealthAnalysis['projection']>;
  showScenarios: boolean;
  casesLabel: string;
}) {
  const windowed = proj.risk_window > 1;
  return (
    <details className="table-toggle">
      <summary>Ver tabela da projeção</summary>
      <table className="data-table">
        <thead>
          <tr>
            <th>Semana</th>
            <th className="num">{casesLabel}</th>
            <th className="num">Faixa provável</th>
            {showScenarios && <th className="num">Chuva abaixo / acima</th>}
            {windowed && <th className="num">Soma {proj.risk_window} sem.</th>}
            <th className="num">Limite endêmico (Q3{windowed ? `, ${proj.risk_window} sem.` : ''})</th>
            <th>Nível</th>
          </tr>
        </thead>
        <tbody>
          {proj.scenarios.normal.map((p, i) => (
            <tr key={p.week_start}>
              <td>{fmtWeekRange(p.week_start)}</td>
              <td className="num">{fmt(p.cases)}</td>
              <td className="num">
                {fmt(p.lower)}–{fmt(p.upper)}
              </td>
              {showScenarios && (
                <td className="num">
                  {fmt(proj.scenarios.seco[i].cases)} / {fmt(proj.scenarios.chuvoso[i].cases)}
                </td>
              )}
              {windowed && <td className="num">{fmt(p.risk_window_sum)}</td>}
              <td className="num">{fmt(windowed ? p.risk_window_q3 : p.endemic_q3)}</td>
              <td>
                <RiskBadge level={p.risk} size="sm" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

// ================================================================ histórico
function HistoryPanel({ data, range, setRange }: { data: ClimateHealthAnalysis; range: Range; setRange: (r: Range) => void }) {
  const rows = useMemo(() => {
    const years = range === 'all' ? 99 : Number(range);
    const cutoff = new Date();
    cutoff.setFullYear(cutoff.getFullYear() - years);
    return data.series.filter((s) => new Date(s.week_start) >= cutoff && s.cases != null);
  }, [data, range]);

  return (
    <Panel
      title="Série histórica: casos e chuva semana a semana"
      subtitle="Os dois gráficos compartilham o eixo do tempo: passe o mouse para comparar a mesma semana. Picos de casos tendem a vir algumas semanas depois do início da estação chuvosa (abr–jul)."
      actions={
        <Segmented<Range>
          ariaLabel="Período"
          value={range}
          onChange={setRange}
          options={[
            { value: '2', label: '2 anos' },
            { value: '5', label: '5 anos' },
            { value: 'all', label: 'Desde 2015' },
          ]}
        />
      }
      className="full"
    >
      <h4 className="sub-chart-title">
        {data.label} · {data.cases_label} por semana
      </h4>
      <ResponsiveContainer width="100%" height={200}>
        <ComposedChart data={rows} syncId="hist" margin={{ top: 4, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="week_start" {...axisProps} tickFormatter={(v) => fmtDate(v, { month: 'short', year: '2-digit' })} minTickGap={40} />
          <YAxis {...axisProps} width={48} tickFormatter={fmtCompact} />
          <Tooltip cursor={{ stroke: C.axis }} content={<HistoryTooltip />} />
          <Area dataKey="cases" stroke={C.cases} strokeWidth={2} fill={C.cases} fillOpacity={0.1} dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
      <h4 className="sub-chart-title">Chuva semanal (mm, reanálise ERA5)</h4>
      <ResponsiveContainer width="100%" height={140}>
        <BarChart data={rows} syncId="hist" margin={{ top: 4, right: 16, bottom: 0, left: 0 }} barCategoryGap={1}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="week_start" {...axisProps} tickFormatter={(v) => fmtDate(v, { month: 'short', year: '2-digit' })} minTickGap={40} />
          <YAxis {...axisProps} width={48} />
          <Tooltip cursor={{ fill: 'rgba(148,163,184,0.08)' }} content={<HistoryTooltip />} />
          <Bar dataKey="rain_mm" fill={C.rain} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </Panel>
  );
}

const HistoryTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <ChartTooltip
      title={`Semana ${fmtWeekRange(label)}/${label.slice(0, 4)}`}
      rows={[
        { key: 'c', label: 'casos', value: fmt(p.cases), color: C.cases },
        { key: 'r', label: 'chuva', value: p.rain_mm == null ? '—' : `${fmt(p.rain_mm, 1)} mm`, color: C.rain },
        ...(p.temp_c != null ? [{ key: 't', label: 'temperatura média', value: `${fmt(p.temp_c, 1)} °C`, color: C.inkMuted }] : []),
      ]}
    />
  );
};

// ================================================================ defasagem
function LagPanel({ data }: { data: ClimateHealthAnalysis }) {
  const best = data.best_lag.lag_weeks;
  const lim = Math.max(0.4, ...data.lag_profile.map((d) => Math.abs(d.rho) + 0.05)) > 0.4 ? 0.6 : 0.4;
  const ticks = lim === 0.6 ? [-0.6, -0.3, 0, 0.3, 0.6] : [-0.4, -0.2, 0, 0.2, 0.4];
  const rainDesc = data.lag_window === 1 ? 'a chuva da semana' : `a chuva acumulada em ${data.lag_window} semanas`;
  return (
    <Panel
      title="Quanto tempo depois da chuva os casos sobem?"
      subtitle={`Correlação (Spearman) entre ${rainDesc} e os casos k semanas depois. A aba Correlações detalha temperatura, umidade e significância.`}
    >
      <Legend
        items={[
          { label: 'Série bruta (inclui o efeito da estação)', color: C.rain, kind: 'bar' },
          { label: 'Descontada a sazonalidade', color: C.compare, kind: 'bar' },
        ]}
      />
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={data.lag_profile} margin={{ top: 16, right: 8, bottom: 16, left: 0 }} barGap={2} barCategoryGap="22%">
          <CartesianGrid {...gridProps} />
          <XAxis
            dataKey="lag_weeks"
            {...axisProps}
            label={{ value: 'semanas após a chuva', position: 'insideBottom', offset: -10, fill: C.inkSecondary, fontSize: 12 }}
          />
          <YAxis {...axisProps} width={40} domain={[-lim, lim]} ticks={ticks} tickFormatter={(v) => v.toFixed(1).replace('.', ',')} />
          <ReferenceLine y={0} stroke={C.axis} />
          <Tooltip
            cursor={{ fill: 'rgba(148,163,184,0.08)' }}
            content={({ active, payload, label }: any) =>
              active && payload?.length ? (
                <ChartTooltip
                  title={`${label} semana${label === 1 ? '' : 's'} depois`}
                  rows={[
                    { key: 'r', label: 'série bruta', value: payload[0].payload.rho.toFixed(2).replace('.', ','), color: C.rain },
                    { key: 'a', label: 'sem sazonalidade', value: payload[0].payload.rho_adjusted.toFixed(2).replace('.', ','), color: C.compare },
                  ]}
                />
              ) : null
            }
          />
          <Bar dataKey="rho" fill={C.rain} maxBarSize={12} radius={[3, 3, 3, 3]} isAnimationActive={false}>
            {data.lag_profile.map((d) => (
              <Cell key={d.lag_weeks} fillOpacity={d.lag_weeks === best ? 1 : 0.55} />
            ))}
          </Bar>
          <Bar dataKey="rho_adjusted" fill={C.compare} maxBarSize={12} radius={[3, 3, 3, 3]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
      <p className="panel-footnote">
        Pico em <strong>{best === 0 ? 'zero semanas' : `${best} semana${best > 1 ? 's' : ''}`}</strong> (ρ ={' '}
        {data.best_lag.rho.toFixed(2).replace('.', ',')}). Sem a sazonalidade, ρ ={' '}
        {data.best_lag.rho_adjusted.toFixed(2).replace('.', ',')} no mesmo atraso.
      </p>
    </Panel>
  );
}

// ================================================================ modelo
const VARIANT_LABEL: Record<ModelVariant, string> = {
  base: 'sazonalidade',
  rain: 'a chuva',
  temp: 'a temperatura',
  both: 'chuva e temperatura',
};

function ModelPanel({ data }: { data: ClimateHealthAnalysis }) {
  const m = data.model;
  const sens = 'wet_50pct_change' in m.rain_sensitivity ? m.rain_sensitivity : null;
  const climateMode = m.mode === 'climate_driven';
  const imp = m.improvement_pct;
  const verdict =
    m.chosen === 'base'
      ? { cls: 'no', pill: 'Não', text: `Nem chuva (${fmtPct(-imp.rain)} de erro) nem temperatura (${fmtPct(-imp.temp)}) melhoraram a previsão; a projeção não usa clima.` }
      : {
          cls: 'yes',
          pill: imp[m.chosen as Exclude<ModelVariant, 'base'>] >= 5 ? 'Sim' : 'Sim, modestamente',
          text: `Com ${VARIANT_LABEL[m.chosen]}, o erro cai ${fmt(imp[m.chosen as Exclude<ModelVariant, 'base'>], 1)}%${climateMode ? '' : ' (média de 2, 4 e 8 semanas)'}. Chuva sozinha: ${fmtPct(-imp.rain)} de erro; temperatura sozinha: ${fmtPct(-imp.temp)}.`,
        };
  const cols: { key: keyof ModelHorizon; label: string; variant?: ModelVariant }[] = [
    { key: 'mae_persistence', label: m.baseline_label },
    { key: 'mae_base', label: climateMode ? 'Sazonalidade' : 'Tendência + sazonalidade', variant: 'base' },
    { key: 'mae_rain', label: '+ chuva', variant: 'rain' },
    { key: 'mae_temp', label: '+ temperatura', variant: 'temp' },
    { key: 'mae_both', label: '+ ambos', variant: 'both' },
  ];
  const horizons = climateMode ? m.horizons : m.horizons.filter((h) => [1, 2, 4, 6, 8].includes(h.horizon));
  return (
    <Panel
      title="Chuva e temperatura ajudam a prever?"
      subtitle={`Erro médio absoluto (casos/semana) em validação temporal desde ${m.backtest_start.slice(0, 4)}: cada previsão usa só dados anteriores a ela. Coluna marcada = modelo usado.`}
    >
      <div className="model-verdict">
        <span className={`verdict-pill ${verdict.cls}`}>{verdict.pill}</span>
        <span>{verdict.text}</span>
      </div>
      <div className="table-scroll">
        <table className="data-table compact">
          <thead>
            <tr>
              <th>{climateMode ? 'Previsão' : 'Horizonte'}</th>
              {cols.map((c) => (
                <th key={c.key} className={`num ${c.variant === m.chosen ? 'chosen' : ''}`}>
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {horizons.map((h) => {
              const best = Math.min(...cols.map((c) => h[c.key] as number));
              return (
                <tr key={h.horizon}>
                  <td>{climateMode ? 'mesma semana' : `${h.horizon} sem.`}</td>
                  {cols.map((c) => (
                    <td
                      key={c.key}
                      className={`num ${h[c.key] === best ? 'best' : ''} ${c.variant === m.chosen ? 'chosen' : ''}`}
                    >
                      {fmt(h[c.key] as number, 1)}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {sens && m.chosen !== 'base' && (
        <p className="panel-footnote">
          Sensibilidade estimada{m.transmission_months ? ' (temporada fev–jun)' : ''}: chuva <strong>50% acima</strong>{' '}
          do normal → <strong>{fmtPct(sens.wet_50pct_change)}</strong> casos; <strong>50% abaixo</strong> →{' '}
          <strong>{fmtPct(sens.dry_50pct_change)}</strong>; temperatura <strong>+1 °C</strong> →{' '}
          <strong>{fmtPct(sens.temp_plus1_change)}</strong>.
        </p>
      )}
    </Panel>
  );
}

// ================================================================ sazonalidade
function SeasonalPanel({ data }: { data: ClimateHealthAnalysis }) {
  const year = data.coverage.last_week.slice(0, 4);
  const rows = data.seasonal_profile.map((p: SeasonalPoint) => ({
    ...p,
    casesBand: p.cases_p25 != null && p.cases_p75 != null ? [p.cases_p25, p.cases_p75] : null,
    rainBand: p.rain_p25 != null && p.rain_p75 != null ? [p.rain_p25, p.rain_p75] : null,
  }));
  const tick = (w: number) => MONTHS[MONTH_TICKS.indexOf(w)] ?? weekToMonth(w);
  const ticks = MONTH_TICKS;

  return (
    <Panel
      title={`Ano típico × ${year}: quando chove e quando os casos sobem`}
      subtitle="Faixa = metade central dos anos anteriores (P25–P75); linha tracejada = mediana histórica."
      className="full"
    >
      <div className="ch-grid-2 tight">
        <div>
          <h4 className="sub-chart-title">Casos por semana do ano</h4>
          <Legend
            items={[
              { label: `${year}`, color: C.cases, kind: 'line' },
              { label: `${Number(year) - 1}`, color: C.compare, kind: 'line' },
              { label: 'Mediana histórica', color: C.reference, kind: 'dashed' },
            ]}
          />
          <ResponsiveContainer width="100%" height={220}>
            <ComposedChart data={rows} syncId="season" margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid {...gridProps} />
              <XAxis dataKey="week" {...axisProps} ticks={ticks} tickFormatter={tick} />
              <YAxis {...axisProps} width={48} tickFormatter={fmtCompact} />
              <Tooltip cursor={{ stroke: C.axis }} content={<SeasonTooltip year={year} />} />
              <Area dataKey="casesBand" stroke="none" fill={C.reference} fillOpacity={0.14} isAnimationActive={false} />
              <Line dataKey="cases_median" stroke={C.reference} strokeWidth={1.5} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
              <Line dataKey="cases_previous" stroke={C.compare} strokeWidth={2} dot={false} isAnimationActive={false} />
              <Line dataKey="cases_current" stroke={C.cases} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <div>
          <h4 className="sub-chart-title">Chuva por semana do ano (mm)</h4>
          <Legend
            items={[
              { label: `${year}`, color: C.rain, kind: 'line' },
              { label: 'Mediana histórica', color: C.reference, kind: 'dashed' },
            ]}
          />
          <ResponsiveContainer width="100%" height={220}>
            <ComposedChart data={rows} syncId="season" margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid {...gridProps} />
              <XAxis dataKey="week" {...axisProps} ticks={ticks} tickFormatter={tick} />
              <YAxis {...axisProps} width={48} />
              <Tooltip cursor={{ stroke: C.axis }} content={<SeasonTooltip year={year} />} />
              <Area dataKey="rainBand" stroke="none" fill={C.reference} fillOpacity={0.14} isAnimationActive={false} />
              <Line dataKey="rain_median" stroke={C.reference} strokeWidth={1.5} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
              <Line dataKey="rain_current" stroke={C.rain} strokeWidth={2} dot={false} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>
    </Panel>
  );
}

const SeasonTooltip = ({ active, payload, label, year }: any) => {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload as SeasonalPoint;
  return (
    <ChartTooltip
      title={`Semana ${label} (${weekToMonth(label)})`}
      rows={[
        { key: 'c', label: `casos ${year}`, value: fmt(p.cases_current), color: C.cases },
        { key: 'p', label: `casos ${Number(year) - 1}`, value: fmt(p.cases_previous), color: C.compare },
        { key: 'm', label: 'casos: mediana histórica', value: fmt(p.cases_median), color: C.reference, dashed: true },
        { key: 'r', label: `chuva ${year}`, value: p.rain_current == null ? '—' : `${fmt(p.rain_current, 1)} mm`, color: C.rain },
        { key: 'rm', label: 'chuva: mediana histórica', value: `${fmt(p.rain_median, 1)} mm`, color: C.reference, dashed: true },
      ]}
    />
  );
};

// ================================================================ método
function MethodPanel({ data }: { data: ClimateHealthAnalysis }) {
  const climateMode = data.model.mode === 'climate_driven';
  return (
    <details className="method">
      <summary>Metodologia, fontes e limitações</summary>
      <div className="method-body">
        {climateMode ? (
          <p>
            <strong>Casos:</strong> microdados do SINAN (DATASUS), residentes em Recife, agregados pela semana de início
            dos sintomas; as {data.coverage.dropped_recent_weeks} semanas mais recentes publicadas são descartadas por
            atraso de notificação. {data.flood_contact_pct != null && <>{fmt(data.flood_contact_pct)}% das notificações
            relatam contato com água ou lama de enchente.</>}
          </p>
        ) : (
          <p>
            <strong>Casos:</strong> <code>casos_est</code> do InfoDengue — casos notificados corrigidos do atraso de
            notificação (nowcasting). As semanas mais recentes são revisadas diariamente.
          </p>
        )}
        <p>
          <strong>Clima:</strong> reanálise ERA5 (Open-Meteo Archive) para o ponto de Recife, desde 2015 — chuva,
          temperatura e umidade diárias — e previsão de chuva Open-Meteo para os próximos 16 dias.
        </p>
        <p>
          <strong>Modelo:</strong> regressão ridge em log(casos+1).{' '}
          {climateMode
            ? 'As notificações da semana são explicadas pela sazonalidade (harmônicos), pela anomalia de chuva das semanas t, t-1 e t-2 e pela anomalia de temperatura das 8 semanas anteriores — sem usar casos recentes, que só chegam com ~2 meses de atraso.'
            : 'Um modelo por horizonte (1–8 semanas), com casos recentes e sazonalidade (harmônicos), mais, conforme a variante, a anomalia de chuva das 10 semanas anteriores e das seguintes (ativa em fev–jun) e a anomalia de temperatura das 8 semanas anteriores.'}{' '}
          Quatro variantes (base, +chuva, +temperatura, +ambos) passam pela mesma validação temporal; só entra na
          projeção a que reduz o erro da base em mais de 1%. A faixa provável é o intervalo de 80% dos erros da
          validação. O nível de risco compara a projeção com o canal endêmico (quartis dos últimos 7 anos na mesma
          semana{climateMode ? ', em somas de 4 semanas' : ''}).
        </p>
        <p>
          <strong>Limitações:</strong> a reanálise subestima o total absoluto de chuva de Recife (~1.400 mm/ano vs.
          ~2.200 mm nas estações), mas preserva a variação semanal; os dados são municipais (sem bairro); correlação
          não implica causalidade{climateMode ? '' : ' — o tamanho das epidemias depende também de imunidade e sorotipos circulantes'}.
        </p>
        <ul className="sources">
          {data.sources.map((s) => (
            <li key={s.name}>
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.name}
              </a>{' '}
              — {s.field}
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}
