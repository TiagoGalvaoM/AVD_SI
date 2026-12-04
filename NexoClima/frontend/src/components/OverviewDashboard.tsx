import { useEffect, useMemo, useState } from 'react';
import { Area, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis, CartesianGrid } from 'recharts';
import { AlertTriangle, ArrowRight, CheckCircle2, CloudRain, Database, FileText, Info } from 'lucide-react';
import { useClimateHealth } from '../hooks/useClimateHealth';
import type { ClimateHealthAnalysis, RiskLevel } from '../types/climateHealth';
import type { Measurement, SourceStatus } from '../types';
import {
  C,
  ChartTooltip,
  Legend,
  Panel,
  RiskBadge,
  StatTile,
  axisProps,
  fmt,
  fmtCompact,
  fmtDate,
  fmtWeekRange,
  gridProps,
} from './charts/kit';
import './ClimateHealth.css';

type Nav = (view: 'climate_health' | 'sources' | 'weather' | 'bulletin') => void;

// ------------------------------------------------------------------ dados
function useRecifeRain() {
  const [state, setState] = useState<{ obs24h: { mean: number; max: number; station: string; n: number; at: string } | null; next7d: number | null }>({
    obs24h: null,
    next7d: null,
  });
  useEffect(() => {
    const now = new Date();
    const dayAgo = new Date(now.getTime() - 26 * 36e5).toISOString();
    const in7d = new Date(now.getTime() + 7 * 864e5).toISOString();
    Promise.all([
      fetch(`/api/v1/measurements?indicator=rain_24h_obs&start=${dayAgo}&limit=1000`).then((r) => r.json()),
      fetch(`/api/v1/measurements?indicator=precipitation&source=open_meteo&start=${now.toISOString()}&end=${in7d}&limit=1000`).then((r) => r.json()),
    ])
      .then(([obs, fc]: [Measurement[], Measurement[]]) => {
        // última leitura de cada estação APAC no município de Recife
        const latest = new Map<string, Measurement>();
        obs
          .filter((m) => (m.metadata as any)?.municipality === 'Recife')
          .forEach((m) => {
            const code = (m.metadata as any).station_code;
            const prev = latest.get(code);
            if (!prev || prev.reference_time < m.reference_time) latest.set(code, m);
          });
        const st = [...latest.values()];
        const top = st.reduce<Measurement | null>((a, m) => (!a || m.value > a.value ? m : a), null);
        const forecast = fc.filter((m) => (m as any).measurement_type !== 'observed');
        setState({
          obs24h: st.length
            ? {
                mean: st.reduce((a, m) => a + m.value, 0) / st.length,
                max: top!.value,
                station: String((top!.metadata as any).station_name ?? '').replace(/^\[[^\]]*\]\s*/, ''),
                n: st.length,
                at: st.map((m) => m.reference_time).sort().slice(-1)[0],
              }
            : null,
          next7d: forecast.length ? forecast.reduce((a, m) => a + m.value, 0) : null,
        });
      })
      .catch(() => undefined);
  }, []);
  return state;
}

// frescor esperado por frequência de atualização
const MAX_AGE_HOURS: Record<string, number> = { hourly: 3, daily: 48, weekly: 24 * 9, monthly: 24 * 45 };
const SOURCE_LABEL: Record<string, string> = {
  open_meteo: 'Previsão do tempo (Open-Meteo)',
  open_meteo_archive: 'Clima histórico (ERA5)',
  infodengue: 'Arboviroses (InfoDengue)',
  apac: 'Chuva observada (APAC)',
  recife_opendata: 'Notificações (Dados Abertos Recife)',
  sedec: 'Defesa Civil (SEDEC)',
  sinan_datasus: 'Leptospirose (SINAN/DATASUS)',
  recife_arbo_ds: 'Arboviroses por distrito (Dados Abertos)',
};

function sourceHealth(s: SourceStatus) {
  // frescor = última coleta bem-sucedida (uma execução interrompida fica 'running' sem fim)
  const ref = s.last_success ?? s.last_finished;
  const ageH = ref ? (Date.now() - new Date(ref).getTime()) / 36e5 : Infinity;
  const limit = MAX_AGE_HOURS[s.update_frequency ?? ''] ?? null;
  const failing = s.last_status === 'error';
  const stale = limit != null && ageH > limit;
  // fontes carregadas por script, sem execução registrada, mas com dados no banco
  const never = !ref && !(s.total_measurements > 0);
  return { ageH, ok: !failing && !stale, failing, stale: stale && !never, manual: limit == null || !ref, never };
}

const ago = (h: number) =>
  !Number.isFinite(h) ? 'nunca' : h < 1 ? 'há < 1 h' : h < 48 ? `há ${Math.round(h)} h` : `há ${Math.round(h / 24)} dias`;

// ------------------------------------------------------------------ view
export const OverviewDashboard = ({ onNavigate }: { onNavigate: Nav }) => {
  const dengue = useClimateHealth('dengue');
  const chik = useClimateHealth('chikungunya');
  const lepto = useClimateHealth('leptospirose');
  const rain = useRecifeRain();
  const [sources, setSources] = useState<SourceStatus[]>([]);

  useEffect(() => {
    fetch('/api/v1/sources/status')
      .then((r) => r.json())
      .then(setSources)
      .catch(() => undefined);
  }, []);

  const alerts = useMemo(() => {
    const out: { level: RiskLevel; text: string }[] = [];
    for (const d of [dengue.data, chik.data, lepto.data]) {
      if (!d?.projection) continue;
      if (d.model.mode === 'climate_driven') {
        const now = d.projection.scenarios.normal[d.projection.scenarios.normal.length - 1];
        if (now && (now.risk === 'alerta' || now.risk === 'epidemia'))
          out.push({
            level: now.risk,
            text: `${d.label}: pela chuva observada e prevista, ~${fmt(now.risk_window_sum)} notificações estimadas nas 4 semanas até ${fmtWeekRange(now.week_start)}, ${
              now.risk === 'epidemia' ? 'acima do limite do canal endêmico' : 'na faixa de alerta do canal endêmico'
            }.`,
          });
        continue;
      }
      const worst = d.projection.scenarios.normal.find((p) => p.risk === 'epidemia') ?? d.projection.scenarios.normal.find((p) => p.risk === 'alerta');
      if (worst)
        out.push({
          level: worst.risk,
          text: `${d.label}: projeção de ${fmt(worst.cases)} casos na semana ${fmtWeekRange(worst.week_start)}, ${
            worst.risk === 'epidemia' ? 'acima do limite do canal endêmico' : 'na faixa de alerta do canal endêmico'
          }.`,
        });
    }
    if (rain.obs24h && rain.obs24h.max >= 50)
      out.push({ level: 'epidemia', text: `Chuva forte: ${fmt(rain.obs24h.max, 1)} mm em 24h na estação ${rain.obs24h.station}.` });
    else if (rain.obs24h && rain.obs24h.max >= 25)
      out.push({ level: 'alerta', text: `Chuva moderada: ${fmt(rain.obs24h.max, 1)} mm em 24h na estação ${rain.obs24h.station}.` });
    const failing = sources.filter((s) => sourceHealth(s).failing);
    if (failing.length)
      out.push({ level: 'alerta', text: `Falha na última coleta: ${failing.map((s) => SOURCE_LABEL[s.source_name] ?? s.source_name).join(', ')}.` });
    return out;
  }, [dengue.data, chik.data, lepto.data, rain.obs24h, sources]);

  return (
    <div className="ch-view">
      <div className="stat-row">
        <DiseaseTile data={dengue.data} />
        <DiseaseTile data={chik.data} />
        <DiseaseTile data={lepto.data} />
        <StatTile
          label="Chuva nas últimas 24 h · estações APAC em Recife"
          value={rain.obs24h ? fmt(rain.obs24h.mean, 1) : '—'}
          unit="mm (média)"
          detail={
            rain.obs24h
              ? `máx. ${fmt(rain.obs24h.max, 1)} mm (${rain.obs24h.station}) · ${rain.obs24h.n} estações · ${new Date(rain.obs24h.at).toLocaleString('pt-BR', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' })}`
              : 'sem leituras recentes'
          }
        />
        <StatTile
          label="Chuva prevista · próximos 7 dias"
          value={rain.next7d != null ? fmt(rain.next7d, 1) : '—'}
          unit="mm"
          detail="Open-Meteo (modelo de previsão)"
        />
      </div>

      <section className={`alerts-box ${alerts.length ? 'has-alerts' : ''}`} aria-live="polite">
        <h3>
          {alerts.length ? <AlertTriangle size={16} /> : <CheckCircle2 size={16} />}
          {alerts.length ? `${alerts.length} ponto${alerts.length > 1 ? 's' : ''} de atenção` : 'Nenhum alerta ativo'}
        </h3>
        {alerts.length ? (
          <ul>
            {alerts.map((a) => (
              <li key={a.text}>
                <RiskBadge level={a.level} size="sm" /> <span>{a.text}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p>Monitorando projeção de arboviroses frente ao canal endêmico, chuva forte (≥ 25 mm/24h) e falhas de coleta.</p>
        )}
      </section>

      <Panel
        title="Doenças: últimas 26 semanas e projeção"
        subtitle="Arboviroses: casos estimados (InfoDengue), projeção por tendência, sazonalidade e — quando melhora a previsão — clima. Leptospirose: notificações do SINAN e, nas semanas ainda não publicadas, estimativa pela chuva."
        actions={
          <>
            <button className="ghost-button" onClick={() => onNavigate('bulletin')}>
              <FileText size={14} /> Boletim (PDF)
            </button>
            <button className="ghost-button" onClick={() => onNavigate('climate_health')}>
              Análise Clima × Doenças <ArrowRight size={14} />
            </button>
          </>
        }
        className="full"
      >
        <Legend
          items={[
            { label: 'Casos estimados', color: C.cases, kind: 'line' },
            { label: 'Projeção', color: C.cases, kind: 'dashed' },
            { label: 'Faixa provável', color: C.cases, kind: 'band' },
            { label: 'Limite do canal endêmico', color: C.reference, kind: 'dashed' },
          ]}
        />
        <div className="ch-grid-3">
          {[dengue.data, chik.data, lepto.data].map((d, i) => (
            <MiniProjection key={i} data={d} />
          ))}
        </div>
      </Panel>

      <Panel
        title="Fontes de dados"
        subtitle="Situação da última coleta de cada pipeline, comparada à frequência esperada."
        actions={
          <button className="ghost-button" onClick={() => onNavigate('sources')}>
            Detalhes <ArrowRight size={14} />
          </button>
        }
      >
        <ul className="source-list">
          {sources.map((s) => {
            const h = sourceHealth(s);
            return (
              <li key={s.source_id}>
                <Database size={14} />
                <span className="source-name">{SOURCE_LABEL[s.source_name] ?? s.provider ?? s.source_name}</span>
                <span className="source-age">{ago(h.ageH)}</span>
                <span className={`source-state ${h.failing ? 'bad' : h.stale ? 'warn' : h.manual || h.never ? 'manual' : 'ok'}`}>
                  {h.failing ? 'falhou' : h.never ? 'sem registro' : h.stale ? 'atrasada' : h.manual ? 'carga manual' : 'em dia'}
                </span>
              </li>
            );
          })}
        </ul>
      </Panel>

      <p className="ch-footnote">
        <Info size={13} /> Para chuva por estação e previsão detalhada, veja{' '}
        <button className="link-button" onClick={() => onNavigate('weather')}>
          Clima
        </button>
        .
      </p>
    </div>
  );
};

function DiseaseTile({ data }: { data: ClimateHealthAnalysis | null }) {
  if (!data) return <StatTile label="Carregando…" value="—" />;
  const obs = data.series.filter((s) => s.cases != null);
  const last = obs[obs.length - 1];
  const sc = data.projection?.scenarios.normal ?? [];
  if (data.model.mode === 'climate_driven') {
    const now = sc[sc.length - 1];
    return (
      <StatTile
        label={`${data.label} · estimativa pela chuva`}
        value={now ? fmt(now.cases) : '—'}
        unit="notif./sem."
        detail={
          now
            ? `${fmtWeekRange(now.week_start)} · faixa ${fmt(now.lower)}–${fmt(now.upper)} · SINAN até ${fmtWeekRange(data.coverage.last_week)}`
            : 'sem estimativa'
        }
      >
        {now && <RiskBadge level={now.risk} size="sm" />}
      </StatTile>
    );
  }
  const p4 = sc[3];
  return (
    <StatTile
      label={`${data.label} · casos estimados na última semana`}
      value={fmt(last?.cases)}
      detail={`SE ${fmtWeekRange(last.week_start)} · em 4 semanas: ~${fmt(p4?.cases)} (${fmt(p4?.lower)}–${fmt(p4?.upper)})`}
    >
      {p4 && <RiskBadge level={p4.risk} size="sm" />}
    </StatTile>
  );
}

function MiniProjection({ data }: { data: ClimateHealthAnalysis | null }) {
  const rows = useMemo(() => {
    if (!data?.projection) return [];
    const obs = data.series.filter((s) => s.cases != null).slice(-26);
    const out: Record<string, unknown>[] = obs.map((s) => ({ week: s.week_start, observed: s.cases }));
    out[out.length - 1].central = obs[obs.length - 1].cases;
    data.projection.scenarios.normal.forEach((p) =>
      out.push({ week: p.week_start, central: p.cases, band: [p.lower, p.upper], q3: p.endemic_q3 }),
    );
    return out;
  }, [data]);

  if (!data) return <div className="ch-skeleton">Carregando…</div>;
  return (
    <div>
      <h4 className="sub-chart-title">
        <CloudRain size={13} style={{ verticalAlign: '-2px' }} /> {data.label}
      </h4>
      <ResponsiveContainer width="100%" height={180}>
        <ComposedChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="week" {...axisProps} tickFormatter={(v) => fmtDate(v)} minTickGap={28} />
          <YAxis {...axisProps} width={42} tickFormatter={fmtCompact} />
          <Tooltip
            cursor={{ stroke: C.axis }}
            content={({ active, payload, label }: any) =>
              active && payload?.length ? (
                <ChartTooltip
                  title={`Semana ${fmtWeekRange(label)}`}
                  rows={[
                    ...(payload[0].payload.observed != null
                      ? [{ key: 'o', label: 'casos', value: fmt(payload[0].payload.observed), color: C.cases }]
                      : []),
                    ...(payload[0].payload.band
                      ? [
                          { key: 'c', label: 'estimativa', value: fmt(payload[0].payload.central), color: C.cases, dashed: true },
                          {
                            key: 'b',
                            label: 'faixa provável',
                            value: `${fmt(payload[0].payload.band[0])}–${fmt(payload[0].payload.band[1])}`,
                            color: C.cases,
                            band: true,
                          },
                        ]
                      : []),
                  ]}
                />
              ) : null
            }
          />
          <Area dataKey="band" stroke="none" fill={C.cases} fillOpacity={0.16} isAnimationActive={false} />
          <Line dataKey="q3" stroke={C.reference} strokeWidth={1.5} strokeDasharray="2 4" dot={false} isAnimationActive={false} />
          <Line dataKey="observed" stroke={C.cases} strokeWidth={2} dot={false} isAnimationActive={false} />
          <Line dataKey="central" stroke={C.cases} strokeWidth={2} strokeDasharray="6 4" dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
