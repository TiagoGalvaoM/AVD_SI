import { useEffect, useMemo, useState } from 'react';
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, XAxis, YAxis } from 'recharts';
import { Download, Printer } from 'lucide-react';
import type { ClimateHealthAnalysis, Disease, RiskLevel } from '../types/climateHealth';
import type { CorrelationOverview } from '../types/correlation';
import { STATUS, fmt, fmtDate, fmtPct, fmtWeekRange } from './charts/kit';
import { useCachedJson } from '../hooks/useCachedJson';
import './Bulletin.css';

/** Cores para papel (superfície branca): passos claros da paleta de referência. */
const P = { cases: '#d4561a', rain: '#257de0', ref: '#666666', grid: '#e5e7eb', axis: '#9ca3af', ink: '#191919', ink2: '#555555' };

const DISEASES: Disease[] = ['dengue', 'chikungunya', 'leptospirose'];

interface AnomalyEpisode {
  indicator_name: string;
  timestamp: string;
  end: string;
  count: number;
  period_label: string;
  value: number;
  unit: string;
  severity: string;
  reference_label: string;
  direction?: string;
}

const woy = (iso: string) => {
  const d = new Date(`${iso}T12:00:00`);
  return Math.min(53, Math.floor((d.getTime() - new Date(d.getFullYear(), 0, 1).getTime()) / 864e5 / 7) + 1);
};

/** Semana epidemiológica (domingo a sábado; SE 1 contém 4 de janeiro). */
const epiWeek = (iso: string) => {
  const d = new Date(`${iso}T12:00:00`);
  const sunday = new Date(d);
  sunday.setDate(d.getDate() - d.getDay());
  const sat = new Date(sunday);
  sat.setDate(sunday.getDate() + 6);
  const year = sat.getFullYear();
  const jan4 = new Date(year, 0, 4, 12);
  const firstSunday = new Date(jan4);
  firstSunday.setDate(jan4.getDate() - jan4.getDay());
  return { year, week: Math.round((sunday.getTime() - firstSunday.getTime()) / (7 * 864e5)) + 1 };
};

function useAll() {
  const [data, setData] = useState<Partial<Record<Disease, ClimateHealthAnalysis>>>({});
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    Promise.all(
      DISEASES.map((d) =>
        fetch(`/api/v1/climate-health/${d}`)
          .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${d}: HTTP ${r.status}`))))
          .then((j: ClimateHealthAnalysis) => [d, j] as const),
      ),
    )
      .then((pairs) => alive && setData(Object.fromEntries(pairs)))
      .catch((e) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, []);
  return { data, error, ready: DISEASES.every((d) => data[d]) };
}

// ======================================================================= view
export const BulletinView = () => {
  const { data, error, ready } = useAll();
  const corr = useCachedJson<CorrelationOverview>('/api/v1/climate-correlations');
  const anomalies = useCachedJson<{ significant_anomalies: AnomalyEpisode[] }>('/api/v1/anomalies/summary?days_back=30');

  const ref = data.dengue;
  const se = ref ? epiWeek(ref.coverage.last_week) : null;
  const issued = new Date().toLocaleDateString('pt-BR', { day: '2-digit', month: 'long', year: 'numeric' });

  const print = () => {
    const prev = document.title;
    document.title = `Boletim NexoClima - SE ${se?.week ?? ''}-${se?.year ?? ''}`;
    window.print();
    setTimeout(() => (document.title = prev), 500);
  };

  return (
    <div className="bulletin-wrap">
      <div className="bulletin-actions no-print">
        <p>
          O boletim reúne a situação atual em uma página A4. Use <strong>Baixar PDF</strong> e escolha “Salvar como PDF”
          no destino da impressão.
        </p>
        <button className="primary-button" onClick={print} disabled={!ready}>
          <Download size={16} /> Baixar PDF
        </button>
        <button className="ghost-button" onClick={print} disabled={!ready}>
          <Printer size={14} /> Imprimir
        </button>
      </div>

      {error && <div className="ch-error no-print">Não foi possível montar o boletim: {error}</div>}
      {!ready && !error && <div className="ch-skeleton no-print">Montando o boletim…</div>}

      {ready && ref && se && (
        <article className="bulletin" aria-label="Boletim semanal">
          <header className="b-header">
            <div>
              <p className="b-kicker">NexoClima · Vigidesastres · Secretaria de Saúde do Recife</p>
              <h1>Boletim Clima × Doenças — Recife</h1>
              <p className="b-sub">
                Semana epidemiológica {se.week}/{se.year} ({fmtWeekRange(ref.coverage.last_week)}) · emitido em {issued}
              </p>
            </div>
          </header>

          <section>
            <h2>1. Situação e projeção</h2>
            <SituationTable data={data as Record<Disease, ClimateHealthAnalysis>} />
          </section>

          <section>
            <h2>2. Clima recente e previsto</h2>
            <ClimateBlock data={ref} />
          </section>

          <section className="b-charts">
            {DISEASES.map((d) => (
              <MiniChart key={d} a={data[d]!} />
            ))}
          </section>

          <section>
            <h2>3. O que a análise mostra</h2>
            <Findings data={data as Record<Disease, ClimateHealthAnalysis>} corr={corr.data} />
          </section>

          <section>
            <h2>4. Anomalias dos últimos 30 dias</h2>
            <Anomalies list={anomalies.data?.significant_anomalies ?? []} />
          </section>

          <footer className="b-footer">
            <p>
              <strong>Método.</strong> Arboviroses: casos estimados do InfoDengue (nowcasting), projeção por regressão
              validada fora da amostra desde 2022, com chuva e/ou temperatura apenas quando reduzem o erro. Leptospirose:
              notificações do SINAN (residentes), estimadas pela chuva observada e prevista nas semanas ainda não
              publicadas. Nível = posição frente ao canal endêmico (quartis dos 7 anos anteriores na mesma semana).
              Correlações: Spearman com correção para autocorrelação e comparações múltiplas. Associação estatística
              não implica causalidade.
            </p>
            <p>
              <strong>Fontes.</strong> InfoDengue (Fiocruz/FGV) · SINAN/DATASUS · Open-Meteo (reanálise ERA5 e previsão)
              · APAC. Gerado automaticamente pelo NexoClima.
            </p>
          </footer>
        </article>
      )}
    </div>
  );
};

// ================================================================ blocos
const Badge = ({ level }: { level: RiskLevel }) => {
  const s = STATUS[level] ?? STATUS.indefinido;
  return (
    <span className="b-badge" style={{ ['--status' as string]: s.color }}>
      <s.Icon size={12} aria-hidden /> {s.label}
    </span>
  );
};

function SituationTable({ data }: { data: Record<Disease, ClimateHealthAnalysis> }) {
  return (
    <table className="b-table situation">
      <thead>
        <tr>
          <th>Doença</th>
          <th>Último dado</th>
          <th className="num">Casos na semana</th>
          <th className="num">vs. 4 sem. anteriores</th>
          <th>Próximas semanas</th>
          <th>Nível</th>
        </tr>
      </thead>
      <tbody>
        {DISEASES.map((d) => {
          const a = data[d];
          const obs = a.series.filter((s) => s.cases != null);
          const last = obs[obs.length - 1];
          const prev = obs.slice(-5, -1).map((s) => s.cases ?? 0);
          const mean = prev.reduce((x, y) => x + y, 0) / Math.max(prev.length, 1);
          const ch = mean > 0 && last?.cases != null ? ((last.cases - mean) / mean) * 100 : null;
          const sc = a.projection?.scenarios.normal ?? [];
          const climate = a.model.mode === 'climate_driven';
          const p = climate ? sc[sc.length - 1] : sc[3];
          return (
            <tr key={d}>
              <td>
                <strong>{a.label}</strong>
                <div className="b-muted">{climate ? 'notificações (SINAN)' : 'casos estimados (InfoDengue)'}</div>
              </td>
              <td>SE de {fmtDate(a.coverage.last_week)}</td>
              <td className="num">{fmt(last?.cases)}</td>
              <td className="num">{ch == null ? '—' : fmtPct(ch)}</td>
              <td>
                {p ? (
                  <>
                    ~{fmt(p.cases)} na semana de {fmtDate(p.week_start)} <span className="b-muted">(faixa {fmt(p.lower)}–{fmt(p.upper)})</span>
                    {climate && <div className="b-muted">estimativa pela chuva; {fmt(p.risk_window_sum)} nas últimas 4 sem.</div>}
                  </>
                ) : (
                  '—'
                )}
              </td>
              <td>{p ? <Badge level={p.risk} /> : '—'}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function ClimateBlock({ data }: { data: ClimateHealthAnalysis }) {
  const seasonal = new Map(data.seasonal_profile.map((p) => [p.week, p]));
  const weeks = data.series.filter((s) => s.rain_mm != null).slice(-4);
  const rain4 = weeks.reduce((a, s) => a + (s.rain_mm ?? 0), 0);
  const normal4 = weeks.reduce((a, s) => a + (seasonal.get(woy(s.week_start))?.rain_median ?? 0), 0);
  const tWeeks = data.series.filter((s) => s.temp_c != null).slice(-4);
  const tMean = tWeeks.reduce((a, s) => a + (s.temp_c ?? 0), 0) / Math.max(tWeeks.length, 1);
  const tNormal =
    tWeeks.reduce((a, s) => a + (seasonal.get(woy(s.week_start))?.temp_median ?? 0), 0) / Math.max(tWeeks.length, 1);
  const future = data.projection?.rain_weeks ?? [];
  const fcDays = future.reduce((a, w) => a + (w.known_days - w.observed_days), 0);
  const fcRain = future.reduce((a, w) => a + ((w.known_rain_mm ?? 0) - (w.observed_rain_mm ?? 0)), 0);
  return (
    <div className="b-tiles">
      <div>
        <span className="b-label">Chuva nas últimas 4 semanas</span>
        <span className="b-value">{fmt(rain4)} mm</span>
        <span className="b-muted">{normal4 > 0 ? `${fmt((rain4 / normal4) * 100)}% do normal para a época` : ''}</span>
      </div>
      <div>
        <span className="b-label">Temperatura média · 4 semanas</span>
        <span className="b-value">{fmt(tMean, 1)} °C</span>
        <span className="b-muted">
          {tNormal > 0 ? `${tMean - tNormal >= 0 ? '+' : '−'}${fmt(Math.abs(tMean - tNormal), 1)} °C vs. o normal da época` : ''}
        </span>
      </div>
      <div>
        <span className="b-label">Chuva prevista</span>
        <span className="b-value">{fmt(fcRain)} mm</span>
        <span className="b-muted">próximos {fcDays} dias (Open-Meteo)</span>
      </div>
    </div>
  );
}

function MiniChart({ a }: { a: ClimateHealthAnalysis }) {
  const rows = useMemo(() => {
    const obs = a.series.filter((s) => s.cases != null).slice(-20);
    const out: Record<string, unknown>[] = obs.map((s) => ({ w: s.week_start, obs: s.cases }));
    const sc = a.projection?.scenarios.normal ?? [];
    if (out.length && sc.length) out[out.length - 1].proj = obs[obs.length - 1].cases;
    sc.forEach((p) => out.push({ w: p.week_start, proj: p.cases, band: [p.lower, p.upper], q3: p.endemic_q3 }));
    return out;
  }, [a]);
  const climate = a.model.mode === 'climate_driven';
  return (
    <figure className="b-fig">
      <figcaption>
        <strong>{a.label}</strong> · {climate ? 'notificações e estimativa' : 'casos e projeção'}
      </figcaption>
      <ComposedChart width={228} height={116} data={rows} margin={{ top: 6, right: 6, bottom: 0, left: -18 }}>
        <CartesianGrid stroke={P.grid} vertical={false} />
        <XAxis dataKey="w" tick={{ fontSize: 9, fill: P.ink2 }} tickLine={false} axisLine={{ stroke: P.axis }} tickFormatter={(v) => fmtDate(v)} minTickGap={18} />
        <YAxis tick={{ fontSize: 9, fill: P.ink2 }} tickLine={false} axisLine={false} width={44} />
        {a.projection && <ReferenceLine x={a.projection.origin_week} stroke={P.axis} strokeDasharray="2 2" />}
        <Area dataKey="band" stroke="none" fill={P.cases} fillOpacity={0.15} isAnimationActive={false} />
        <Line dataKey="q3" stroke={P.ref} strokeDasharray="2 3" strokeWidth={1} dot={false} isAnimationActive={false} />
        <Line dataKey="obs" stroke={P.cases} strokeWidth={1.75} dot={false} isAnimationActive={false} />
        <Line dataKey="proj" stroke={P.cases} strokeWidth={1.75} strokeDasharray="4 3" dot={false} isAnimationActive={false} />
      </ComposedChart>
      <div className="b-fig-legend">
        <span className="k solid" /> observado <span className="k dashed" /> {climate ? 'estimado' : 'projeção'}{' '}
        <span className="k band" /> faixa 80% <span className="k ref" /> limite endêmico
      </div>
    </figure>
  );
}

const VAR_LABEL: Record<string, string> = {
  rain: 'chuva da semana',
  rain_4w: 'chuva acumulada em 4 semanas',
  heavy_days: 'dias de chuva forte',
  temp: 'temperatura média',
  temp_max: 'temperatura máxima',
  humidity: 'umidade',
};
const MODEL_TEXT = { base: 'sem clima', rain: 'com chuva', temp: 'com temperatura', both: 'com chuva e temperatura' };

function Findings({ data, corr }: { data: Record<Disease, ClimateHealthAnalysis>; corr: CorrelationOverview | null }) {
  return (
    <ul className="b-findings">
      {DISEASES.map((d) => {
        const a = data[d];
        const sig = (corr?.rows ?? [])
          .filter((r) => r.disease === d && r.tier_adj === 'significativa')
          .sort((x, y) => Math.abs(y.rho_adj) - Math.abs(x.rho_adj));
        const annualRain = corr?.annual.find((r) => r.disease === d && r.variable === 'rain');
        const annualTemp = corr?.annual.find((r) => r.disease === d && r.variable === 'temp');
        const imp = a.model.chosen === 'base' ? null : a.model.improvement_pct[a.model.chosen];
        const pa = corr?.partial_annual?.find((r) => r.disease === d);
        const keepsOwn = sig.length > 0 && sig.slice(0, 2).every((r) => r.tier_partial === 'significativa');
        const r2 = (v: number) => v.toFixed(2).replace('.', ',').replace('-', '−');
        return (
          <li key={d}>
            <strong>{a.label}.</strong>{' '}
            {sig.length ? (
              <>
                Semana a semana, descontada a sazonalidade, há associação significativa com{' '}
                {sig
                  .slice(0, 2)
                  .map((r) => `${VAR_LABEL[r.variable]} (ρ = ${r.rho_adj.toFixed(2).replace('.', ',')}, ${r.lag_adj} sem. antes)`)
                  .join(' e ')}
                {keepsOwn ? ', que se mantém com a temperatura fixa (correlação parcial)' : ''}.{' '}
              </>
            ) : (
              <>Descontada a sazonalidade, nenhuma variável climática tem associação semanal significativa. </>
            )}
            {annualRain && annualRain.p < 0.05 && (
              <>Anos mais chuvosos tiveram {annualRain.rho > 0 ? 'mais' : 'menos'} casos (ρ = {annualRain.rho.toFixed(2).replace('.', ',')}). </>
            )}
            {annualTemp && annualTemp.p < 0.05 && (
              <>Anos mais quentes tiveram {annualTemp.rho > 0 ? 'mais' : 'menos'} casos (ρ = {annualTemp.rho.toFixed(2).replace('.', ',')}). </>
            )}
            {annualRain && annualTemp && annualRain.p < 0.05 && annualTemp.p < 0.05 && pa?.rain && pa?.temp && (
              <>
                Como os anos secos também foram os mais quentes, fixando uma pela outra: temperatura{' '}
                {r2(pa.temp.rho_partial)} ({pa.temp.p_partial < 0.05 ? 'continua significativa' : 'deixa de ser significativa'}),
                chuva {r2(pa.rain.rho_partial)} ({pa.rain.p_partial < 0.05 ? 'continua significativa' : 'deixa de ser significativa'}); resultado frágil com {pa.rain.n} anos.{' '}
              </>
            )}
            Modelo de previsão: {MODEL_TEXT[a.model.chosen]}
            {imp != null ? ` (erro ${fmt(imp, 1)}% menor que sem clima)` : ''}.
            {a.flood_contact_pct != null && <> {fmt(a.flood_contact_pct)}% das notificações relatam contato com enchente.</>}
          </li>
        );
      })}
    </ul>
  );
}

function Anomalies({ list }: { list: AnomalyEpisode[] }) {
  if (!list.length) return <p className="b-muted">Nenhum valor fora do normal para a época no período.</p>;
  return (
    <table className="b-table compact">
      <thead>
        <tr>
          <th>Indicador</th>
          <th>Período</th>
          <th className="num">Pico</th>
          <th>Normal da época</th>
          <th>Severidade</th>
        </tr>
      </thead>
      <tbody>
        {list.slice(0, 5).map((e) => (
          <tr key={`${e.indicator_name}${e.timestamp}`}>
            <td>{e.indicator_name}</td>
            <td>
              {fmtDate(e.timestamp.slice(0, 10))}
              {e.count > 1 && `–${fmtDate(e.end.slice(0, 10))}`} ({e.count} {e.count === 1 ? e.period_label.slice(0, -1) : e.period_label}
              {e.direction ? `, ${e.direction}` : ''})
            </td>
            <td className="num">
              {fmt(e.value, 1)} {e.unit}
            </td>
            <td className="b-muted">{e.reference_label}</td>
            <td>{e.severity}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
