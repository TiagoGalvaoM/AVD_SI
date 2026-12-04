import { useEffect, useMemo, useState } from 'react';
import {
  CartesianGrid,
  ComposedChart,
  LabelList,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Info, RefreshCw } from 'lucide-react';
import type { Disease } from '../types/climateHealth';
import type {
  CorrCell,
  CorrelationAnalysis,
  CorrelationOverview,
  CorrVariable,
  Tier,
  VariableKey,
} from '../types/correlation';
import { C, ChartTooltip, Legend, Panel, Segmented, axisProps, fmt, fmtCompact, gridProps } from './charts/kit';
import { useCachedJson } from '../hooks/useCachedJson';
import { RHO_FULL, divColor } from './charts/scales';
import './ClimateHealth.css';
import './Correlation.css';

type Mode = 'adj' | 'raw';

const DISEASES: { value: Disease; label: string }[] = [
  { value: 'dengue', label: 'Dengue' },
  { value: 'chikungunya', label: 'Chikungunya' },
  { value: 'zika', label: 'Zika' },
  { value: 'leptospirose', label: 'Leptospirose' },
];

// ---------------------------------------------------------------- cores
// Divergente violeta (ρ < 0) ↔ vermelho (ρ > 0), meio neutro próximo da superfície.
// escala divergente validada contra #1e293b: ver charts/scales.ts
const inkOn = (rho: number | null) => (rho != null && Math.abs(rho) / RHO_FULL > 0.7 ? '#0f172a' : C.ink);

const fmtRho = (r: number | null | undefined) =>
  r == null ? '—' : `${r < 0 ? '−' : ''}${Math.abs(r).toFixed(2).replace('.', ',')}`;
const fmtP = (p: number | null | undefined) =>
  p == null ? '—' : p < 0.001 ? '< 0,001' : p.toFixed(3).replace('.', ',');

const tierOf = (c: CorrCell, mode: Mode): Tier => {
  const q = mode === 'adj' ? c.q_adj : c.q_raw;
  const p = mode === 'adj' ? c.p_adj : c.p_raw;
  if (q != null && q < 0.05) return 'significativa';
  if (p != null && p < 0.05) return 'indicio';
  return 'nao_significativa';
};
const TIER_LABEL: Record<Tier, string> = {
  significativa: 'significativa (q < 0,05)',
  indicio: 'indício (p < 0,05, não resiste à correção)',
  nao_significativa: 'não significativa',
};

// ======================================================================= view
export const CorrelationView = () => {
  const [disease, setDisease] = useState<Disease>('leptospirose');
  const [mode, setMode] = useState<Mode>('adj');
  const [sel, setSel] = useState<{ variable: VariableKey; lag: number } | null>(null);
  const overview = useCachedJson<CorrelationOverview>('/api/v1/climate-correlations');
  const { data, loading, error, refresh } = useCachedJson<CorrelationAnalysis>(`/api/v1/climate-correlations/${disease}`);
  const shown = data && data.disease === disease ? data : null;

  // seleção padrão: a associação sem sazonalidade mais forte entre as significativas (ou a chuva acumulada)
  useEffect(() => {
    if (!shown) return;
    const entries = Object.entries(shown.best) as [VariableKey, NonNullable<CorrelationAnalysis['best'][VariableKey]>][];
    const sig = entries.filter(([, b]) => b.tier_adj === 'significativa');
    const pick = (sig.length ? sig : entries.filter(([k]) => k === 'rain_4w')).sort(
      (a, b) => Math.abs(b[1].rho_adj) - Math.abs(a[1].rho_adj),
    )[0];
    if (pick) setSel({ variable: pick[0], lag: pick[1].lag_adj });
  }, [shown?.disease]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="ch-view">
      <div className="ch-toolbar">
        <Segmented<Disease> ariaLabel="Doença" value={disease} onChange={setDisease} options={DISEASES} />
        <div className="ch-toolbar-meta">
          <Segmented<Mode>
            ariaLabel="Série"
            value={mode}
            onChange={setMode}
            options={[
              { value: 'adj', label: 'Sem sazonalidade' },
              { value: 'raw', label: 'Série bruta' },
            ]}
          />
          <button className="ghost-button" onClick={refresh} disabled={loading} title="Recalcular">
            <RefreshCw size={14} className={loading ? 'spin' : ''} /> Recalcular
          </button>
        </div>
      </div>

      <WhyPanel mode={mode} />

      {overview.data && (
        <OverviewMatrix data={overview.data} mode={mode} active={disease} onPick={(d) => setDisease(d)} />
      )}

      {error && !shown && <div className="ch-error">Não foi possível carregar a análise: {error}</div>}
      {!shown && loading && <div className="ch-skeleton">Calculando correlações…</div>}

      {shown && (
        <div className={`ch-content ${loading ? 'is-refreshing' : ''}`}>
          <section className="insights" aria-label="Leitura das correlações">
            <h3>
              <Info size={16} /> {shown.label}: o que as correlações dizem
            </h3>
            <ul>
              {shown.summary.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          </section>
          <Heatmap data={shown} mode={mode} sel={sel} onSelect={setSel} />
          {sel && <CellDetail data={shown} mode={mode} sel={sel} onLag={(lag) => setSel({ ...sel, lag })} />}
          <PartialPanel data={shown} />
          <AnnualPanel data={shown} />
          <CorrMethod />
        </div>
      )}
    </div>
  );
};

// ================================================================ explicação
function WhyPanel({ mode }: { mode: Mode }) {
  return (
    <div className="ch-note corr-why">
      <Info size={16} />
      <span>
        {mode === 'adj' ? (
          <>
            <strong>Sem sazonalidade</strong>: compara o quanto o clima e os casos ficaram <em>acima ou abaixo do normal
            para a época</em>. É a leitura que interessa para antecipar risco — chuva e casos sobem no mesmo período do
            ano, e isso, sozinho, já gera correlação na série bruta.
          </>
        ) : (
          <>
            <strong>Série bruta</strong>: inclui o efeito da estação. Correlações altas aqui podem significar só que clima
            e casos têm o mesmo calendário — compare com a visão sem sazonalidade.
          </>
        )}
      </span>
    </div>
  );
}

// ================================================================ visão geral
function OverviewMatrix({
  data,
  mode,
  active,
  onPick,
}: {
  data: CorrelationOverview;
  mode: Mode;
  active: Disease;
  onPick: (d: Disease) => void;
}) {
  const by = new Map(data.rows.map((r) => [`${r.disease}:${r.variable}`, r]));
  const annual = new Map(data.annual.map((a) => [`${a.disease}:${a.variable}`, a]));
  return (
    <Panel
      title="Todas as doenças: associação mais forte com cada variável"
      subtitle={`Maior |ρ| entre 0 e 12 semanas de defasagem (${mode === 'adj' ? 'sem sazonalidade' : 'série bruta'}), entre parênteses a defasagem em semanas; à direita, a correlação entre totais anuais. Clique numa linha para detalhar.`}
      className="full"
    >
      <div className="table-scroll">
        <table className="corr-overview">
          <thead>
            <tr>
              <th>Doença</th>
              {data.variables.map((v) => (
                <th key={v.key}>{v.label}</th>
              ))}
              <th className="sep">Anual · chuva</th>
              <th>Anual · temperatura</th>
            </tr>
          </thead>
          <tbody>
            {data.diseases.map((d) => (
              <tr
                key={d.key}
                className={d.key === active ? 'active' : ''}
                onClick={() => onPick(d.key)}
                tabIndex={0}
                onKeyDown={(e) => e.key === 'Enter' && onPick(d.key)}
              >
                <th scope="row">{d.label}</th>
                {data.variables.map((v) => {
                  const r = by.get(`${d.key}:${v.key}`);
                  const rho = r ? (mode === 'adj' ? r.rho_adj : r.rho_raw) : null;
                  const lag = r ? (mode === 'adj' ? r.lag_adj : r.lag_raw) : null;
                  const tier: Tier = !r
                    ? 'nao_significativa'
                    : mode === 'adj'
                      ? r.tier_adj
                      : r.sig_raw
                        ? 'significativa'
                        : (r.p_raw ?? 1) < 0.05
                          ? 'indicio'
                          : 'nao_significativa';
                  return (
                    <td key={v.key}>
                      <span className={`corr-chip tier-${tier}`} style={{ background: divColor(rho), color: inkOn(rho) }}>
                        {fmtRho(rho)} <small>({lag})</small>
                      </span>
                    </td>
                  );
                })}
                {(['rain', 'temp'] as VariableKey[]).map((k, i) => {
                  const a = annual.get(`${d.key}:${k}`);
                  const tier: Tier = a && a.p < 0.05 ? 'significativa' : 'nao_significativa';
                  return (
                    <td key={k} className={i === 0 ? 'sep' : ''}>
                      <span
                        className={`corr-chip tier-${tier}`}
                        style={{ background: divColor(a?.rho ?? null), color: inkOn(a?.rho ?? null) }}
                        title={a ? `ρ = ${fmtRho(a.rho)}, p = ${fmtP(a.p)}, ${a.n} anos` : undefined}
                      >
                        {fmtRho(a?.rho)}
                      </span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <HeatLegend />
    </Panel>
  );
}

function HeatLegend() {
  const stops = [-0.5, -0.3, -0.1, 0, 0.1, 0.3, 0.5];
  return (
    <div className="heat-legend">
      <div className="heat-scale">
        <div className="heat-ramp" aria-hidden>
          {stops.map((s) => (
            <span key={s} style={{ background: divColor(s) }} />
          ))}
        </div>
        <div className="heat-ramp-labels">
          <span>−0,5 inversa</span>
          <span>0</span>
          <span>+0,5 direta</span>
        </div>
      </div>
      <ul className="tier-legend">
        <li>
          <span className="corr-chip tier-significativa sample">0,28</span> significativa após correção (q &lt; 0,05)
        </li>
        <li>
          <span className="corr-chip tier-indicio sample">0,26</span> indício (p &lt; 0,05, não resiste à correção)
        </li>
        <li>
          <span className="corr-chip tier-nao_significativa sample">0,12</span> não significativa
        </li>
      </ul>
    </div>
  );
}

// ================================================================ mapa de calor
function Heatmap({
  data,
  mode,
  sel,
  onSelect,
}: {
  data: CorrelationAnalysis;
  mode: Mode;
  sel: { variable: VariableKey; lag: number } | null;
  onSelect: (s: { variable: VariableKey; lag: number }) => void;
}) {
  const lags = Array.from({ length: data.max_lag + 1 }, (_, i) => i);
  const cell = new Map(data.cells.map((c) => [`${c.variable}:${c.lag}`, c]));
  return (
    <Panel
      title={`${data.label}: correlação por variável e defasagem`}
      subtitle={`Spearman entre o clima na semana t−k e os casos na semana t (${data.coverage.weeks} semanas, ${data.coverage.first_week.slice(0, 4)}–${data.coverage.last_week.slice(0, 4)}). Clique numa célula para ver os dados.`}
      className="full"
    >
      <div className="table-scroll">
        <div className="heatmap" style={{ gridTemplateColumns: `minmax(190px, 1.4fr) repeat(${lags.length}, minmax(44px, 1fr))` }} role="grid">
          <div className="hm-corner">semanas depois →</div>
          {lags.map((l) => (
            <div key={l} className="hm-colhead">
              {l}
            </div>
          ))}
          {data.variables.map((v, vi) => (
            <HeatRow
              key={v.key}
              v={v}
              first={vi === 0 || data.variables[vi - 1].group !== v.group}
              lags={lags}
              cell={cell}
              mode={mode}
              sel={sel}
              onSelect={onSelect}
            />
          ))}
        </div>
      </div>
      <HeatLegend />
    </Panel>
  );
}

function HeatRow({
  v,
  first,
  lags,
  cell,
  mode,
  sel,
  onSelect,
}: {
  v: CorrVariable;
  first: boolean;
  lags: number[];
  cell: Map<string, CorrCell>;
  mode: Mode;
  sel: { variable: VariableKey; lag: number } | null;
  onSelect: (s: { variable: VariableKey; lag: number }) => void;
}) {
  return (
    <>
      <div className={`hm-rowhead ${first ? 'group-start' : ''}`}>
        {v.label}
        <small>{v.group}</small>
      </div>
      {lags.map((l) => {
        const c = cell.get(`${v.key}:${l}`);
        const rho = c ? (mode === 'adj' ? c.rho_adj : c.rho_raw) : null;
        const tier = c ? tierOf(c, mode) : 'nao_significativa';
        const active = sel?.variable === v.key && sel.lag === l;
        return (
          <button
            key={l}
            className={`hm-cell tier-${tier} ${active ? 'active' : ''} ${first ? 'group-start' : ''}`}
            style={{ background: divColor(rho), color: inkOn(rho) }}
            onClick={() => onSelect({ variable: v.key, lag: l })}
            aria-label={`${v.label}, ${l} semanas: ρ ${fmtRho(rho)}, ${TIER_LABEL[tier]}`}
            title={`${v.label} · ${l} sem.: ρ ${fmtRho(rho)} · ${TIER_LABEL[tier]}`}
          >
            {fmtRho(rho)}
          </button>
        );
      })}
    </>
  );
}

// ================================================================ detalhe
function binnedMedians(points: { x: number; y: number }[], bins = 6) {
  const s = [...points].sort((a, b) => a.x - b.x);
  const size = Math.ceil(s.length / bins);
  const med = (a: number[]) => {
    const t = [...a].sort((x, y) => x - y);
    const m = Math.floor(t.length / 2);
    return t.length % 2 ? t[m] : (t[m - 1] + t[m]) / 2;
  };
  const out: { x: number; trend: number }[] = [];
  for (let i = 0; i < s.length; i += size) {
    const chunk = s.slice(i, i + size);
    if (chunk.length >= 5) out.push({ x: med(chunk.map((p) => p.x)), trend: med(chunk.map((p) => p.y)) });
  }
  return out;
}

function CellDetail({
  data,
  mode,
  sel,
  onLag,
}: {
  data: CorrelationAnalysis;
  mode: Mode;
  sel: { variable: VariableKey; lag: number };
  onLag: (lag: number) => void;
}) {
  const v = data.variables.find((x) => x.key === sel.variable)!;
  const c = data.cells.find((x) => x.variable === sel.variable && x.lag === sel.lag)!;
  const adj = mode === 'adj';

  const points = useMemo(() => {
    const w = data.weekly;
    const xKey = (adj ? `${sel.variable}_a` : sel.variable) as keyof (typeof w)[number];
    const yKey = adj ? 'cases_a' : 'cases';
    const out: { x: number; y: number; week: string }[] = [];
    for (let i = sel.lag; i < w.length; i++) {
      const x = w[i - sel.lag][xKey] as number | null | undefined;
      const y = w[i][yKey] as number | null;
      if (x != null && y != null) out.push({ x, y, week: w[i].week_start });
    }
    return out;
  }, [data, sel, adj]);
  const trend = useMemo(() => binnedMedians(points), [points]);

  const profile = data.cells
    .filter((x) => x.variable === sel.variable)
    .map((x) => ({
      lag: x.lag,
      raw: x.rho_raw,
      adj: x.rho_adj,
      sigRaw: tierOf(x, 'raw'),
      sigAdj: tierOf(x, 'adj'),
    }));

  const rho = adj ? c.rho_adj : c.rho_raw;
  const tier = tierOf(c, mode);
  const xLabel = adj
    ? `${v.label}: ${v.log ? 'anomalia (log)' : `anomalia (${v.unit})`} — ${sel.lag} sem. antes`
    : `${v.label} (${v.unit}) — ${sel.lag} sem. antes`;
  const yLabel = adj ? 'Casos: anomalia (log)' : `${data.cases_label}`;

  return (
    <div className="ch-grid-2">
      <Panel
        title={`${v.label} × ${data.label.toLowerCase()} · ${sel.lag} semana${sel.lag === 1 ? '' : 's'} depois`}
        subtitle={
          adj
            ? 'Cada ponto é uma semana. Eixos = desvio em relação ao normal da mesma semana do ano (0 = normal). Linha = mediana dos casos por faixa de clima.'
            : 'Cada ponto é uma semana, valores brutos. Linha = mediana dos casos por faixa de clima.'
        }
      >
        <div className="corr-stats">
          <span className={`corr-chip tier-${tier}`} style={{ background: divColor(rho), color: inkOn(rho) }}>
            ρ = {fmtRho(rho)}
          </span>
          <span>
            p = {fmtP(adj ? c.p_adj : c.p_raw)} · q = {fmtP(adj ? c.q_adj : c.q_raw)} · n = {c.n ?? '—'} semanas (efetivo ≈{' '}
            {fmt(adj ? c.n_eff_adj : c.n_eff_raw)})
          </span>
          <span className="corr-tier">{TIER_LABEL[tier]}</span>
        </div>
        <Legend
          items={[
            { label: 'Semanas', color: C.cases, kind: 'bar' },
            { label: 'Mediana por faixa', color: C.ink, kind: 'line' },
          ]}
        />
        <ResponsiveContainer width="100%" height={280}>
          <ComposedChart margin={{ top: 8, right: 16, bottom: 28, left: 8 }}>
            <CartesianGrid {...gridProps} vertical />
            <XAxis
              type="number"
              dataKey="x"
              {...axisProps}
              domain={['auto', 'auto']}
              tickFormatter={(t) => fmt(t, 1)}
              label={{ value: xLabel, position: 'insideBottom', offset: -16, fill: C.inkSecondary, fontSize: 12 }}
            />
            <YAxis
              type="number"
              dataKey="y"
              {...axisProps}
              width={52}
              tickFormatter={(t) => (adj ? fmt(t, 1) : fmtCompact(t))}
              label={{ value: yLabel, angle: -90, position: 'insideLeft', fill: C.inkSecondary, fontSize: 12, dy: 60 }}
            />
            {adj && <ReferenceLine x={0} stroke={C.axis} />}
            {adj && <ReferenceLine y={0} stroke={C.axis} />}
            <Tooltip
              cursor={{ strokeDasharray: '3 3', stroke: C.axis }}
              content={({ active, payload }: any) => {
                if (!active || !payload?.length) return null;
                const p = payload[0].payload;
                if (p.week == null)
                  return (
                    <ChartTooltip
                      title="Mediana da faixa"
                      rows={[{ key: 't', label: 'casos', value: fmt(p.trend, 2), color: C.ink }]}
                    />
                  );
                return (
                  <ChartTooltip
                    title={`Semana de ${new Date(`${p.week}T12:00:00`).toLocaleDateString('pt-BR')}`}
                    rows={[
                      { key: 'y', label: adj ? 'casos (anomalia log)' : 'casos', value: fmt(p.y, adj ? 2 : 0), color: C.cases },
                      { key: 'x', label: `${v.label.toLowerCase()} ${sel.lag} sem. antes`, value: fmt(p.x, adj ? 2 : 1), color: C.inkSecondary },
                    ]}
                  />
                );
              }}
            />
            <Scatter data={points} fill={C.cases} fillOpacity={0.35} isAnimationActive={false} shape="circle" />
            <Line data={trend} dataKey="trend" type="linear" stroke={C.ink} strokeWidth={2} dot={{ r: 3, fill: C.ink, stroke: C.surface, strokeWidth: 2 }} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </Panel>

      <Panel
        title={`${v.label}: correlação por defasagem`}
        subtitle="Ponto cheio = significativa após correção para comparações múltiplas; vazado = não. Clique para mudar a defasagem."
      >
        <Legend
          items={[
            { label: 'Série bruta', color: C.rain, kind: 'line' },
            { label: 'Sem sazonalidade', color: C.compare, kind: 'line' },
          ]}
        />
        <ResponsiveContainer width="100%" height={300}>
          <ComposedChart
            data={profile}
            margin={{ top: 8, right: 16, bottom: 20, left: 0 }}
            onClick={(e: any) => e?.activeLabel != null && onLag(Number(e.activeLabel))}
          >
            <CartesianGrid {...gridProps} />
            <XAxis
              dataKey="lag"
              {...axisProps}
              label={{ value: 'semanas entre o clima e os casos', position: 'insideBottom', offset: -10, fill: C.inkSecondary, fontSize: 12 }}
            />
            <YAxis {...axisProps} width={44} domain={[-0.6, 0.6]} ticks={[-0.6, -0.3, 0, 0.3, 0.6]} tickFormatter={(t) => fmtRho(t)} />
            <ReferenceLine y={0} stroke={C.axis} />
            <ReferenceLine x={sel.lag} stroke={C.inkMuted} strokeDasharray="3 3" />
            <Tooltip
              cursor={{ stroke: C.axis }}
              content={({ active, payload, label }: any) =>
                active && payload?.length ? (
                  <ChartTooltip
                    title={`${label} semana${label === 1 ? '' : 's'} depois`}
                    rows={[
                      { key: 'r', label: `bruta · ${TIER_LABEL[payload[0].payload.sigRaw as Tier]}`, value: fmtRho(payload[0].payload.raw), color: C.rain },
                      { key: 'a', label: `sem sazonalidade · ${TIER_LABEL[payload[0].payload.sigAdj as Tier]}`, value: fmtRho(payload[0].payload.adj), color: C.compare },
                    ]}
                  />
                ) : null
              }
            />
            <Line
              dataKey="raw"
              stroke={C.rain}
              strokeWidth={2}
              isAnimationActive={false}
              dot={({ key: _k, ...p }: any) => <SigDot key={`r${p.index}`} {...p} color={C.rain} filled={p.payload.sigRaw === 'significativa'} />}
            />
            <Line
              dataKey="adj"
              stroke={C.compare}
              strokeWidth={2}
              isAnimationActive={false}
              dot={({ key: _k, ...p }: any) => <SigDot key={`a${p.index}`} {...p} color={C.compare} filled={p.payload.sigAdj === 'significativa'} />}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </Panel>
    </div>
  );
}

const SigDot = ({ cx, cy, color, filled }: { cx?: number; cy?: number; color: string; filled: boolean }) =>
  cx == null || cy == null ? null : (
    <circle cx={cx} cy={cy} r={4.5} fill={filled ? color : C.surface} stroke={color} strokeWidth={2} />
  );

// ================================================================ escala anual
function AnnualPanel({ data }: { data: CorrelationAnalysis }) {
  const charts: { key: 'rain' | 'heavy_days' | 'temp'; label: string; unit: string; color: string }[] = [
    { key: 'rain', label: 'Chuva total do ano', unit: 'mm', color: C.rain },
    { key: 'heavy_days', label: 'Dias de chuva forte no ano', unit: 'dias', color: C.rain },
    { key: 'temp', label: 'Temperatura média do ano', unit: '°C', color: C.temp },
  ];
  const col = data.annual_rain_temp_rho;
  return (
    <Panel
      title="Escala anual: anos mais chuvosos ou mais quentes têm mais casos?"
      subtitle={`Cada ponto é um ano completo (${data.annual.length} anos). Com tão poucos pontos, só associações fortes são distinguíveis do acaso.`}
      className="full"
    >
      <div className="annual-grid">
        {charts.map((ch) => {
          const a = data.annual_correlation[ch.key];
          const pts = data.annual
            .filter((r) => r[ch.key] != null && r.cases != null)
            .map((r) => ({ x: r[ch.key] as number, y: r.cases as number, year: String(r.year).slice(2) }));
          return (
            <div key={ch.key}>
              <h4 className="sub-chart-title">
                {ch.label}{' '}
                {a && (
                  <span className={`annual-rho ${a.p < 0.05 ? 'sig' : ''}`}>
                    ρ = {fmtRho(a.rho)} · p = {fmtP(a.p)}
                  </span>
                )}
              </h4>
              <ResponsiveContainer width="100%" height={220}>
                <ComposedChart margin={{ top: 12, right: 16, bottom: 24, left: 4 }}>
                  <CartesianGrid {...gridProps} vertical />
                  <XAxis
                    type="number"
                    dataKey="x"
                    {...axisProps}
                    domain={['auto', 'auto']}
                    tickFormatter={(t) => fmt(t, ch.unit === '°C' ? 1 : 0)}
                    label={{ value: ch.unit, position: 'insideBottomRight', offset: -8, fill: C.inkSecondary, fontSize: 12 }}
                  />
                  <YAxis type="number" dataKey="y" {...axisProps} width={52} tickFormatter={fmtCompact} />
                  <Tooltip
                    content={({ active, payload }: any) =>
                      active && payload?.length ? (
                        <ChartTooltip
                          title={`20${payload[0].payload.year}`}
                          rows={[
                            { key: 'y', label: 'casos no ano', value: fmt(payload[0].payload.y), color: C.cases },
                            { key: 'x', label: ch.label.toLowerCase(), value: `${fmt(payload[0].payload.x, 1)} ${ch.unit}`, color: ch.color },
                          ]}
                        />
                      ) : null
                    }
                  />
                  <Scatter data={pts} fill={ch.color} isAnimationActive={false}>
                    <LabelList dataKey="year" position="top" fill={C.inkSecondary} fontSize={11} formatter={(y: string) => `'${y}`} />
                  </Scatter>
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          );
        })}
      </div>
      {col != null && Math.abs(col) >= 0.5 && (
        <p className="panel-footnote">
          Nesses anos, chuva e temperatura andaram juntas (ρ = {fmtRho(col)}): anos secos tendem a ser mais quentes (como
          em episódios de El Niño). Por isso, na escala anual, não dá para separar o efeito do calor do da seca.
        </p>
      )}
    </Panel>
  );
}

// ====================================================== correlação parcial
const PARTIAL_MAX = 0.5;
const TIER_SHORT: Record<Tier, string> = { significativa: 'significativa', indicio: 'indício', nao_significativa: 'não significativa' };
const pos = (r: number) => `${((Math.max(-PARTIAL_MAX, Math.min(PARTIAL_MAX, r)) + PARTIAL_MAX) / (2 * PARTIAL_MAX)) * 100}%`;

function PartialPanel({ data }: { data: CorrelationAnalysis }) {
  const label = (k: VariableKey) => data.variables.find((v) => v.key === k)?.label ?? k;
  const rows = data.partial.weekly;
  const annual = (['rain', 'heavy_days', 'temp'] as const).filter((k) => data.partial.annual[k]);
  if (!rows.length) return null;
  return (
    <Panel
      title="Efeito próprio: separando chuva e temperatura"
      subtitle="Correlação parcial: o quanto cada variável se associa aos casos quando a outra é mantida fixa. Se a associação some, ela vinha da variável controlada; se fica, é efeito próprio. Sem sazonalidade, cada variável na defasagem em que mais se associou."
      className="full"
    >
      {data.partial_summary.length > 0 && (
        <ul className="partial-summary">
          {data.partial_summary.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      )}
      <div className="table-scroll">
        <table className="partial-table">
          <thead>
            <tr>
              <th scope="col">Variável</th>
              <th scope="col">Mantida fixa</th>
              <th scope="col" className="partial-axis-head">
                <span>−0,5</span>
                <span>0</span>
                <span>+0,5</span>
              </th>
              <th scope="col" className="num">ρ simples</th>
              <th scope="col" className="num">ρ parcial</th>
              <th scope="col" className="num">Sobra</th>
              <th scope="col">Nível (parcial)</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const lo = Math.min(r.rho, r.rho_partial);
              const hi = Math.max(r.rho, r.rho_partial);
              return (
                <tr key={r.variable}>
                  <th scope="row">
                    {label(r.variable)}
                    <small>{r.lag} sem. antes</small>
                  </th>
                  <td className="partial-ctrl">
                    {r.controls.map((c) => `${label(c.variable).toLowerCase()} (${c.lag} sem.)`).join(' e ')}
                  </td>
                  <td className="partial-track-cell">
                    <div
                      className="partial-track"
                      role="img"
                      aria-label={`ρ simples ${fmtRho(r.rho)}, ρ parcial ${fmtRho(r.rho_partial)}`}
                    >
                      <span className="partial-zero" />
                      <span className="partial-link" style={{ left: pos(lo), width: `calc(${pos(hi)} - ${pos(lo)})` }} />
                      <span className="partial-dot simple" style={{ left: pos(r.rho) }} title={`ρ simples ${fmtRho(r.rho)}`} />
                      <span
                        className={`partial-dot filled tier-${r.tier}`}
                        style={{ left: pos(r.rho_partial), background: divColor(r.rho_partial) }}
                        title={`ρ parcial ${fmtRho(r.rho_partial)}`}
                      />
                    </div>
                  </td>
                  <td className="num">{fmtRho(r.rho)}</td>
                  <td className="num">
                    <strong>{fmtRho(r.rho_partial)}</strong>
                  </td>
                  <td className="num">{r.retained == null ? '—' : `${fmt(r.retained * 100)}%`}</td>
                  <td>
                    <span className={`tier-text t-${r.tier}`}>{TIER_SHORT[r.tier]}</span>
                    <small className="partial-p">
                      p = {fmtP(r.p_partial)} · q = {fmtP(r.q_partial)}
                    </small>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <ul className="tier-legend partial-legend">
        <li>
          <span className="partial-dot simple static" /> ρ simples (sem controle)
        </li>
        <li>
          <span className="partial-dot filled static" style={{ background: divColor(0.3) }} /> ρ parcial (com a outra
          variável fixa)
        </li>
        {data.partial.weekly_rain_temp_rho != null && (
          <li>
            Chuva × temperatura, semana a semana sem sazonalidade: ρ = {fmtRho(data.partial.weekly_rain_temp_rho)}
          </li>
        )}
      </ul>

      {annual.length > 0 && (
        <>
          <h4 className="sub-chart-title partial-annual-title">Escala anual ({data.partial.annual[annual[0]]!.n} anos)</h4>
          <table className="data-table partial-annual">
            <thead>
              <tr>
                <th scope="col">Variável do ano</th>
                <th scope="col">Mantida fixa</th>
                <th scope="col" className="num">ρ simples</th>
                <th scope="col" className="num">p</th>
                <th scope="col" className="num">ρ parcial</th>
                <th scope="col" className="num">p</th>
              </tr>
            </thead>
            <tbody>
              {annual.map((k) => {
                const a = data.partial.annual[k]!;
                const name = { rain: 'Chuva total', heavy_days: 'Dias de chuva forte', temp: 'Temperatura média' }[k];
                const ctrl = { rain: 'chuva total', temp: 'temperatura média' }[a.control as 'rain' | 'temp'];
                return (
                  <tr key={k}>
                    <th scope="row">{name}</th>
                    <td>{ctrl}</td>
                    <td className="num">{fmtRho(a.rho)}</td>
                    <td className={`num ${a.p < 0.05 ? 'sig-strong' : ''}`}>{fmtP(a.p)}</td>
                    <td className="num">
                      <strong>{fmtRho(a.rho_partial)}</strong>
                    </td>
                    <td className={`num ${a.p_partial < 0.05 ? 'sig-strong' : ''}`}>{fmtP(a.p_partial)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="panel-footnote">
            Com só {data.partial.annual[annual[0]]!.n} anos e duas variáveis no modelo, o teste anual tem pouco poder: um p
            acima de 0,05 não prova ausência de efeito, e um p pouco abaixo de 0,05 pode mudar com um ano a mais de dados.
          </p>
        </>
      )}
    </Panel>
  );
}

// ================================================================ método
function CorrMethod() {
  return (
    <details className="method">
      <summary>Metodologia: como ler estas correlações</summary>
      <div className="method-body">
        <p>
          <strong>Correlação de Spearman (ρ)</strong>: mede se, quando uma variável sobe, a outra tende a subir (ρ &gt;
          0) ou a cair (ρ &lt; 0), sem supor relação linear. |ρ| &lt; 0,1 desprezível, 0,1–0,3 fraca, 0,3–0,5
          moderada, &gt; 0,5 forte.
        </p>
        <p>
          <strong>Defasagem</strong>: o clima da semana t−k é comparado aos casos da semana t, para k = 0 a 12 — o
          clima precisa vir antes dos casos (ciclo do mosquito, incubação, tempo até a notificação). A chuva acumulada
          em 4 semanas e os dias de chuva forte (≥ 20 mm) capturam efeitos acumulados e extremos.
        </p>
        <p>
          <strong>Sem sazonalidade</strong>: de cada semana se subtrai a mediana da mesma semana do ano (na escala log
          para chuva e casos). Assim a correlação responde se semanas <em>mais chuvosas/quentes que o normal para a
          época</em> são seguidas de <em>mais casos que o normal</em>, e não apenas que ambos seguem o mesmo
          calendário.
        </p>
        <p>
          <strong>Significância</strong>: semanas vizinhas não são independentes (autocorrelação), o que faria qualquer
          teste comum apontar significância demais. O p-valor usa o tamanho efetivo de amostra de Pyper &amp; Peterman
          (1998), calculado a partir da autocorrelação das duas séries. Como são testadas 78 combinações (6 variáveis × 13
          defasagens), o q-valor de Benjamini–Hochberg controla a taxa de falsas descobertas: “significativa” exige q
          &lt; 0,05; “indício” = p &lt; 0,05 que não resiste à correção.
        </p>
        <p>
          <strong>Correlação parcial</strong>: chuva e temperatura variam juntas (semanas e anos secos tendem a ser mais
          quentes). Para separar, calcula-se o ρ entre a variável e os casos depois de remover, por regressão linear
          sobre os postos, o que a variável controlada explica de cada uma (Spearman parcial). Variáveis de chuva são
          controladas pela temperatura média; as de temperatura, pela chuva acumulada em 4 semanas; a umidade, pelas
          duas. O p-valor usa o N efetivo menos o número de controles, com correção de Benjamini–Hochberg entre as 6
          variáveis. A defasagem de cada variável é a de maior |ρ| simples, o que favorece um pouco a variável testada.
        </p>
        <p>
          <strong>Limites</strong>: correlação não é causalidade; a reanálise ERA5 representa um ponto de Recife e
          subestima o total de chuva; casos de arboviroses dependem também de imunidade e sorotipos. O teste de
          previsão (aba Clima × Doenças) complementa esta análise: verifica se o clima de fato melhora a previsão fora
          da amostra.
        </p>
        <ul className="sources">
          <li>
            Pyper, B. J. &amp; Peterman, R. M. (1998). Comparison of methods to account for autocorrelation in correlation
            analyses of fish data. <em>Can. J. Fish. Aquat. Sci.</em> 55: 2127–2140.
          </li>
          <li>
            Benjamini, Y. &amp; Hochberg, Y. (1995). Controlling the false discovery rate. <em>J. R. Stat. Soc. B</em>{' '}
            57: 289–300.
          </li>
        </ul>
      </div>
    </details>
  );
}
