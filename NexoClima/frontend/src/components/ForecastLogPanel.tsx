import { useMemo } from 'react';
import { CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Info } from 'lucide-react';
import type { ClimateHealthAnalysis } from '../types/climateHealth';
import type { ForecastLogEvaluation } from '../types/forecastLog';
import { C, ChartTooltip, Legend, Panel, axisProps, fmt, fmtCompact, fmtDate, fmtWeekRange, gridProps } from './charts/kit';
import { useCachedJson } from '../hooks/useCachedJson';

const pct = (v: number | null) => (v == null ? '—' : `${fmt(v * 100)}%`);
const addWeeks = (iso: string, w: number) => {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + 7 * w);
  return d.toISOString().slice(0, 10);
};

/**
 * Registro de previsões: o que o sistema previu no dia (linhas tracejadas, uma por emissão)
 * contra o que aconteceu (linha cheia), e o erro real comparado ao erro esperado pelo backtest.
 */
export function ForecastLogPanel({ data }: { data: ClimateHealthAnalysis }) {
  const { data: log, error } = useCachedJson<ForecastLogEvaluation>(`/api/v1/forecast-log/${data.disease}`);

  const { rows, origins } = useMemo(() => {
    if (!log?.points.length) return { rows: [], origins: [] as string[] };
    const origins = [...new Set(log.points.map((p) => p.origin_week))].sort();
    const first = origins[0];
    const byWeek = new Map<string, Record<string, unknown>>();
    const row = (w: string) => {
      if (!byWeek.has(w)) byWeek.set(w, { week: w });
      return byWeek.get(w)!;
    };
    // observado: de 8 semanas antes da primeira emissão até o último dado
    for (const s of data.series) {
      if (s.cases != null && s.week_start >= addWeeks(first, -8)) row(s.week_start).observed = s.cases;
    }
    for (const p of log.points) {
      const r = row(p.target_week);
      r[`o_${p.origin_week}`] = p.cases;
      // a linha de cada emissão parte do último valor observado naquele momento
      const o = row(p.origin_week);
      if (o.observed != null && o[`o_${p.origin_week}`] == null) o[`o_${p.origin_week}`] = o.observed;
    }
    return { rows: [...byWeek.values()].sort((a, b) => String(a.week).localeCompare(String(b.week))), origins };
  }, [log, data.series]);

  if (error) return null;
  if (!log) return null;

  const climateMode = log.mode === 'climate_driven';
  const evaluated = log.counts.avaliada;
  const nextTarget = log.points
    .filter((p) => p.status !== 'avaliada')
    .map((p) => p.target_week)
    .sort()[0];
  const unit = climateMode ? 'notificações' : 'casos';

  return (
    <Panel
      title="Registro de previsões: o que foi previsto × o que aconteceu"
      subtitle={`Cada projeção é gravada no dia em que é emitida (cenário de chuva normal) e comparada ${climateMode ? 'às notificações' : 'aos casos'} quando a semana é publicada${
        log.settle_weeks ? ` e sai da janela de revisão (${log.settle_weeks} semanas)` : ''
      }. Mede o acerto real, incluindo erros da previsão de chuva e revisões dos dados.`}
      className="full"
    >
      {!log.first_issue ? (
        <div className="ch-note">
          <Info size={16} /> Nenhuma previsão registrada ainda. O registro é feito todo dia às 07h (e ao iniciar o
          servidor).
        </div>
      ) : (
        <>
          <div className="flog-facts">
            <span>
              <strong>{log.issues}</strong> emiss{log.issues === 1 ? 'ão' : 'ões'} desde{' '}
              {fmtDate(log.first_issue, { day: '2-digit', month: '2-digit', year: 'numeric' })} (semana de origem)
            </span>
            <span>
              <strong>{evaluated}</strong> avaliada{evaluated === 1 ? '' : 's'} · {log.counts.provisoria} provisória
              {log.counts.provisoria === 1 ? '' : 's'} · {log.counts.aguardando} aguardando dado
            </span>
          </div>

          <Legend
            items={[
              { label: `${climateMode ? 'Notificações' : 'Casos estimados'} (dado atual)`, color: C.cases, kind: 'line' },
              { label: 'Previsão registrada (uma linha por emissão)', color: C.compare, kind: 'dashed' },
            ]}
          />
          <ResponsiveContainer width="100%" height={240}>
            <ComposedChart data={rows} margin={{ top: 8, right: 16, bottom: 4, left: 4 }}>
              <CartesianGrid {...gridProps} />
              <XAxis dataKey="week" {...axisProps} tickFormatter={(w) => fmtDate(w)} minTickGap={24} />
              <YAxis {...axisProps} width={44} tickFormatter={fmtCompact} />
              <ReferenceLine x={log.last_week} stroke={C.reference} strokeDasharray="3 3" />
              <Tooltip
                content={({ active, payload, label }: any) => {
                  if (!active || !payload?.length) return null;
                  const r = payload[0].payload;
                  return (
                    <ChartTooltip
                      title={`Semana ${fmtWeekRange(label)}`}
                      rows={[
                        ...(r.observed != null
                          ? [{ key: 'obs', label: unit, value: fmt(r.observed), color: C.cases }]
                          : []),
                        ...origins
                          .filter((o) => r[`o_${o}`] != null && o !== label)
                          .map((o) => ({
                            key: o,
                            label: `previsto com dados até ${fmtDate(o)}`,
                            value: fmt(r[`o_${o}`] as number),
                            color: C.compare,
                            dashed: true,
                          })),
                      ]}
                    />
                  );
                }}
              />
              <Line dataKey="observed" stroke={C.cases} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
              {origins.map((o, i) => (
                <Line
                  key={o}
                  dataKey={`o_${o}`}
                  stroke={C.compare}
                  strokeOpacity={i === origins.length - 1 ? 1 : 0.35 + (0.5 * i) / Math.max(origins.length - 1, 1)}
                  strokeWidth={i === origins.length - 1 ? 2 : 1.5}
                  strokeDasharray="5 4"
                  dot={false}
                  connectNulls
                  isAnimationActive={false}
                />
              ))}
            </ComposedChart>
          </ResponsiveContainer>

          {evaluated === 0 ? (
            <p className="panel-footnote">
              Ainda não há previsões avaliáveis.{' '}
              {nextTarget && (
                <>
                  A primeira semana-alvo é {fmtWeekRange(nextTarget)}; ela entra na avaliação quando houver dados
                  {log.settle_weeks ? ` até ${fmtWeekRange(addWeeks(nextTarget, log.settle_weeks))}` : ' publicados para ela'}
                  .{' '}
                </>
              )}
              Até lá, o erro esperado é o da validação temporal: ~{fmt(log.mae_backtest_overall, 1)} {unit}/semana.
            </p>
          ) : (
            <div className="table-scroll">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th>Horizonte</th>
                    <th className="num">Avaliadas</th>
                    <th className="num">Erro real</th>
                    <th className="num">Erro esperado</th>
                    <th className="num">Viés</th>
                    <th className="num">Dentro da faixa 80%</th>
                    {!climateMode && <th className="num">Nível certo</th>}
                    {!climateMode && <th className="num">Alertas antecipados</th>}
                  </tr>
                </thead>
                <tbody>
                  {log.by_horizon.map((m) => (
                    <tr key={m.horizon}>
                      <td>{m.horizon} sem.</td>
                      <td className="num">{m.n}</td>
                      <td className="num">{fmt(m.mae, 1)}</td>
                      <td className="num">{fmt(m.mae_backtest, 1)}</td>
                      <td className="num">{m.bias == null ? '—' : `${m.bias > 0 ? '+' : ''}${fmt(m.bias, 1)}`}</td>
                      <td className="num">{pct(m.coverage80)}</td>
                      {!climateMode && <td className="num">{pct(m.risk_hit)}</td>}
                      {!climateMode && (
                        <td className="num">{m.n_alarm ? `${pct(m.alarm_detected)} de ${m.n_alarm}` : '—'}</td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="panel-footnote">
                Erro = média de |previsto − observado| em {unit}/semana; erro esperado = validação temporal do mesmo
                modelo. Viés positivo = superestimou. Uma faixa de 80% bem calibrada contém o observado em ~80% das
                semanas. {!climateMode && 'Alertas antecipados = semanas que ficaram em alerta ou epidemia e que a previsão já apontava.'}
              </p>
            </div>
          )}
        </>
      )}
    </Panel>
  );
}
