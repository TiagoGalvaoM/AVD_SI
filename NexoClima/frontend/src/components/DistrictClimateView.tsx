import { useEffect, useMemo, useState } from 'react';
import { GeoJSON, MapContainer, TileLayer } from 'react-leaflet';
import type { Feature, FeatureCollection, Geometry } from 'geojson';
import type { Layer, PathOptions } from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, XAxis, YAxis } from 'recharts';
import { Info, RefreshCw } from 'lucide-react';
import type { DistrictAnalysis, DistrictDisease, DistrictRow, DistrictVar } from '../types/districts';
import type { Tier } from '../types/correlation';
import { C, Legend, Panel, Segmented, axisProps, fmt, gridProps } from './charts/kit';
import { divColor } from './charts/scales';
import { useCachedJson } from '../hooks/useCachedJson';
import './ClimateHealth.css';
import './Correlation.css';

type MapMetric = 'share' | 'rain' | 'heat' | 'now';

const RECIFE_CENTER: [number, number] = [-8.04, -34.93];
const NO_DATA = '#475569';
const SHARE_RAMP = ['#4a2a1a', '#7a3a16', '#b04d17', '#e8702c', '#fcb27e'];
const RAIN_RAMP = ['#1e2f4a', '#1d4f8a', '#2370cd', '#4f9bf0', '#a5cdfb'];
const MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const weekMonth = (w: number | null) => (w == null ? '—' : MONTHS[Math.min(11, Math.floor(((w - 1) * 7 + 3) / 30.5))]);
const fmtRho = (r: number | null | undefined) => (r == null ? '—' : r.toFixed(2).replace('.', ',').replace('-', '−'));
const short = (label: string) => label.split(' · ')[0];
const inkOn = (rho: number | null) => (rho != null && Math.abs(rho) > 0.35 ? '#0f172a' : '#e2e8f0');

const VAR_SHORT: Record<DistrictVar, string> = {
  rain_4w: 'Chuva 4 sem.',
  heavy_days: 'Dias ≥ 20 mm',
  temp: 'Temp. média',
  temp_max: 'Temp. máxima',
};

function RhoChip({ rho, tier, lag }: { rho: number | null | undefined; tier?: Tier | null; lag?: number }) {
  if (rho == null) return <span className="corr-chip sample">—</span>;
  return (
    <span
      className={`corr-chip tier-${tier ?? 'nao_significativa'}`}
      style={{ background: divColor(rho), color: inkOn(rho) }}
      title={`ρ = ${fmtRho(rho)}${lag != null ? `, ${lag} sem. antes` : ''}${tier ? ` · ${tier.replace('_', ' ')}` : ''}`}
    >
      {fmtRho(rho)}
      {lag != null && <small>({lag})</small>}
    </span>
  );
}

export const DistrictClimateView = () => {
  const [disease, setDisease] = useState<DistrictDisease>('dengue');
  const [metric, setMetric] = useState<MapMetric>('share');
  const [profileVar, setProfileVar] = useState<DistrictVar>('rain_4w');
  const [geo, setGeo] = useState<FeatureCollection | null>(null);
  const { data, loading, error, refresh } = useCachedJson<DistrictAnalysis>(`/api/v1/climate-districts/${disease}`);

  useEffect(() => {
    fetch('/recife_districts.geojson')
      .then((r) => r.json())
      .then(setGeo)
      .catch(() => undefined);
  }, []);

  const ds = useMemo(() => (data?.districts ?? []).filter((d) => d.code !== 'all'), [data]);
  const city = data?.districts.find((d) => d.code === 'all');

  return (
    <div className="ch-view">
      <div className="ch-toolbar">
        <Segmented<DistrictDisease>
          ariaLabel="Doença"
          value={disease}
          onChange={setDisease}
          options={[
            { value: 'dengue', label: 'Dengue' },
            { value: 'chikungunya', label: 'Chikungunya' },
            { value: 'zika', label: 'Zika' },
          ]}
        />
        <div className="ch-toolbar-meta">
          {data && (
            <span>
              Notificações de {data.coverage.first_week.slice(0, 4)} a {data.coverage.last_week.slice(0, 4)} (
              {fmt(data.coverage.weeks)} semanas)
            </span>
          )}
          <button className="ghost-button" onClick={refresh} disabled={loading} title="Recalcular análise">
            <RefreshCw size={14} className={loading ? 'spin' : ''} /> Recalcular
          </button>
        </div>
      </div>

      <div className="ch-note">
        <Info size={16} />
        <span>
          Notificações por distrito sanitário de residência (microdados do SINAN no Portal de Dados Abertos do Recife,
          publicados por ano). O clima histórico é o mesmo para toda a cidade: não existe série longa de chuva por
          bairro. Por isso, a pergunta aqui é se <em>o mesmo clima</em> se associa de forma diferente aos casos em cada
          distrito. Leptospirose não tem distrito nos dados públicos do SINAN.
        </span>
      </div>

      {error && !data && <div className="ch-error">Não foi possível carregar a análise: {error}</div>}
      {!data && loading && <div className="ch-skeleton">Calculando correlações por distrito…</div>}

      {data && (
        <div className={`ch-content ${loading ? 'is-refreshing' : ''}`}>
          <section className="insights" aria-label="Leitura por distrito">
            <h3>
              <Info size={16} /> {data.label} por distrito: o que os dados mostram
            </h3>
            <ul>
              {data.summary.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          </section>

          <div className="map-layout">
            <Panel
              title="Mapa dos distritos sanitários"
              subtitle={
                {
                  share: 'Participação de cada distrito no total de notificações desde 2015.',
                  rain: 'Associação entre chuva acumulada em 4 semanas e notificações (sem sazonalidade). Violeta = menos casos com mais chuva; vermelho = mais casos.',
                  heat: 'Associação entre temperatura máxima e notificações (sem sazonalidade).',
                  now: 'Chuva das últimas 72 h: média das estações APAC/CEMADEN dentro de cada distrito.',
                }[metric]
              }
              actions={
                <Segmented<MapMetric>
                  ariaLabel="Métrica do mapa"
                  value={metric}
                  onChange={setMetric}
                  options={[
                    { value: 'share', label: 'Casos' },
                    { value: 'rain', label: 'Chuva × casos' },
                    { value: 'heat', label: 'Calor × casos' },
                    { value: 'now', label: 'Chuva agora' },
                  ]}
                />
              }
            >
              {geo ? (
                <DistrictMap geo={geo} data={data} metric={metric} />
              ) : (
                <div className="ch-skeleton">Carregando limites dos distritos…</div>
              )}
            </Panel>
            <div className="map-side">
              <Panel title="Chuva agora por distrito" subtitle="Estações automáticas APAC/CEMADEN nas últimas 24 h e 72 h.">
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>Distrito</th>
                      <th className="num">Estações</th>
                      <th className="num">24 h (máx.)</th>
                      <th className="num">72 h (média)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ds.map((d) => {
                      const r = data.current_rain.districts[d.code];
                      return (
                        <tr key={d.code}>
                          <td>{short(d.label)}</td>
                          <td className="num">{r?.stations ?? 0}</td>
                          <td className="num">{r?.rain_24h_max != null ? `${fmt(r.rain_24h_max, 1)} mm` : '—'}</td>
                          <td className="num">{r?.rain_72h_mean != null ? `${fmt(r.rain_72h_mean, 1)} mm` : '—'}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </Panel>
            </div>
          </div>

          <DistrictTable ds={ds} city={city} />

          <Panel
            title="Perfil de defasagem por distrito"
            subtitle="ρ sem sazonalidade entre o clima k semanas antes e as notificações, para k = 0 a 12. Linha cinza = cidade inteira. Curvas parecidas indicam que o clima age igual em todos os distritos."
            className="full"
            actions={
              <Segmented<DistrictVar>
                ariaLabel="Variável climática"
                value={profileVar}
                onChange={setProfileVar}
                options={(['rain_4w', 'heavy_days', 'temp', 'temp_max'] as DistrictVar[]).map((v) => ({
                  value: v,
                  label: VAR_SHORT[v],
                }))}
              />
            }
          >
            <Legend
              items={[
                { label: 'Distrito', color: C.compare, kind: 'line' },
                { label: 'Recife (cidade)', color: C.inkSecondary, kind: 'dashed' },
              ]}
            />
            <div className="ds-multiples">
              {ds.map((d) => (
                <LagMini key={d.code} d={d} city={city} v={profileVar} />
              ))}
            </div>
          </Panel>

          <details className="method">
            <summary>Metodologia e limites da análise por distrito</summary>
            <div className="method-body">
              <p>
                <strong>Dados</strong>: notificações (todas as classificações) por semana de início dos sintomas e distrito
                sanitário de residência, a partir dos microdados anuais do Portal de Dados Abertos do Recife. Registros
                sem distrito (12–19% da dengue em 2015–2016) entram só no total da cidade. Arquivos publicados com o
                conteúdo de outra doença (p. ex. “Zika 2021”) são descartados pelo código CID do agravo.
              </p>
              <p>
                <strong>Método</strong>: o mesmo da aba Correlações, aplicado a cada distrito: Spearman sem sazonalidade,
                defasagens de 0 a 12 semanas, p-valor com N efetivo e correção de Benjamini–Hochberg dentro de cada
                distrito; ρ parcial com a outra família climática fixa. Com 8 distritos, ainda há mais comparações do que
                as corrigidas: diferenças pequenas entre distritos não devem ser lidas como reais.
              </p>
              <p>
                <strong>Limites</strong>: o clima é o mesmo ponto de reanálise para todos os distritos; não há população
                por distrito no sistema, então não se calcula incidência (casos por habitante); os dados vão só até o
                último ano publicado pela prefeitura. A chuva atual por distrito vem das estações dentro de cada polígono
                e serve para acompanhamento, não entra nas correlações.
              </p>
            </div>
          </details>
        </div>
      )}
    </div>
  );
};

function DistrictMap({ geo, data, metric }: { geo: FeatureCollection; data: DistrictAnalysis; metric: MapMetric }) {
  const byNum = useMemo(() => new Map(data.districts.filter((d) => d.ds_number).map((d) => [d.ds_number!, d])), [data]);
  const maxShare = Math.max(0.01, ...data.districts.map((d) => d.share ?? 0));
  const nowMax = Math.max(1, ...Object.values(data.current_rain.districts).map((r) => r.rain_72h_mean ?? 0));

  const valueOf = (d: DistrictRow | undefined): { fill: string; text: string } => {
    if (!d) return { fill: NO_DATA, text: '—' };
    if (metric === 'share') {
      const i = Math.min(SHARE_RAMP.length - 1, Math.floor(((d.share ?? 0) / maxShare) * SHARE_RAMP.length));
      return { fill: SHARE_RAMP[i], text: `${fmt((d.share ?? 0) * 100)}%` };
    }
    if (metric === 'now') {
      const r = data.current_rain.districts[d.code];
      if (r?.rain_72h_mean == null) return { fill: NO_DATA, text: 'sem estação' };
      const i = Math.min(RAIN_RAMP.length - 1, Math.floor((r.rain_72h_mean / nowMax) * RAIN_RAMP.length));
      return { fill: RAIN_RAMP[i], text: `${fmt(r.rain_72h_mean, 1)} mm` };
    }
    const s = d.climate[metric === 'rain' ? 'rain_4w' : 'temp_max'];
    return { fill: s ? divColor(s.rho) : NO_DATA, text: s ? `ρ ${fmtRho(s.rho)}` : '—' };
  };

  const style = (f?: Feature<Geometry, any>): PathOptions => {
    const d = byNum.get(f?.properties?.cdistscodi);
    const s = metric === 'rain' || metric === 'heat' ? d?.climate[metric === 'rain' ? 'rain_4w' : 'temp_max'] : null;
    return {
      fillColor: valueOf(d).fill,
      fillOpacity: 0.85,
      color: s?.tier === 'significativa' ? '#e2e8f0' : '#0f172a',
      weight: s?.tier === 'significativa' ? 3 : 2,
      dashArray: s?.tier === 'indicio' ? '6 4' : undefined,
    };
  };

  const onEach = (f: Feature<Geometry, any>, layer: Layer) => {
    const d = byNum.get(f.properties?.cdistscodi);
    const label = document.createElement('span');
    label.textContent = `${d ? short(d.label) : `DS ${f.properties?.cdistscodi}`}\n${valueOf(d).text}`;
    (layer as any).bindTooltip(label, { permanent: true, direction: 'center', className: 'ds-label' });
  };

  return (
    <>
      <div className="map-frame">
        <MapContainer center={RECIFE_CENTER} zoom={11} style={{ height: 470, width: '100%' }} scrollWheelZoom={false}>
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            className="dark-tiles"
          />
          <GeoJSON key={`${data.disease}-${metric}`} data={geo} style={style} onEachFeature={onEach} />
        </MapContainer>
      </div>
      <div className="ramp-legend" aria-label="Legenda de cores">
        {metric === 'share' &&
          SHARE_RAMP.map((c, i) => (
            <span key={c}>
              <i style={{ background: c }} />
              {fmt((i * maxShare * 100) / SHARE_RAMP.length)}–{fmt(((i + 1) * maxShare * 100) / SHARE_RAMP.length)}%
            </span>
          ))}
        {metric === 'now' &&
          RAIN_RAMP.map((c, i) => (
            <span key={c}>
              <i style={{ background: c }} />
              {fmt((i * nowMax) / RAIN_RAMP.length, 1)}–{fmt(((i + 1) * nowMax) / RAIN_RAMP.length, 1)} mm
            </span>
          ))}
        {(metric === 'rain' || metric === 'heat') && (
          <>
            {[-0.4, -0.2, 0, 0.2, 0.4].map((r) => (
              <span key={r}>
                <i style={{ background: divColor(r) }} />
                {fmtRho(r)}
              </span>
            ))}
            <span>contorno claro = significativa · tracejado = indício</span>
          </>
        )}
        <span>
          <i style={{ background: NO_DATA }} />
          sem dados
        </span>
      </div>
    </>
  );
}

function DistrictTable({ ds, city }: { ds: DistrictRow[]; city?: DistrictRow }) {
  const rows = city ? [...ds, city] : ds;
  const vars: DistrictVar[] = ['rain_4w', 'heavy_days', 'temp', 'temp_max'];
  return (
    <Panel
      title="Distritos: casos, sazonalidade e associação com o clima"
      subtitle="ρ sem sazonalidade na defasagem de maior associação (entre parênteses, semanas antes dos casos). Contorno contínuo = significativa após correção; tracejado = indício. Escala anual: ρ entre totais do ano."
      className="full"
    >
      <div className="table-scroll">
        <table className="data-table ds-table">
          <thead>
            <tr>
              <th>Distrito</th>
              <th className="num">Notificações</th>
              <th className="num">% da cidade</th>
              <th className="num">Confirmadas</th>
              <th>Pico típico</th>
              {vars.map((v) => (
                <th key={v} className="center">
                  {VAR_SHORT[v]}
                </th>
              ))}
              <th className="center sep">Anual · chuva</th>
              <th className="center">Anual · temp.</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.code} className={d.code === 'all' ? 'city-row' : ''}>
                <th scope="row">{d.label}</th>
                <td className="num">{fmt(d.notified)}</td>
                <td className="num">{d.share != null ? `${fmt(d.share * 100, 1)}%` : '100%'}</td>
                <td className="num">
                  {d.confirmed != null ? `${fmt((d.confirmed / Math.max(d.notified, 1)) * 100)}%` : '—'}
                </td>
                <td>
                  {d.peak_week ? `SE ${d.peak_week} (${weekMonth(d.peak_week)})` : '—'}
                </td>
                {vars.map((v) => (
                  <td key={v} className="center">
                    <RhoChip rho={d.climate[v]?.rho} tier={d.climate[v]?.tier} lag={d.climate[v]?.lag} />
                  </td>
                ))}
                {(['rain', 'temp'] as const).map((k, i) => {
                  const a = d.annual[k];
                  const tier: Tier | undefined = a ? (a.p < 0.05 ? 'significativa' : 'nao_significativa') : undefined;
                  return (
                    <td key={k} className={`center ${i === 0 ? 'sep' : ''}`}>
                      <RhoChip rho={a?.rho} tier={tier} />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="panel-footnote">
        Na escala anual (cerca de 11 anos), o contorno indica p &lt; 0,05 sem correção para comparações múltiplas; chuva
        e temperatura anuais andam juntas, então os dois efeitos não se separam nessa escala (ver Correlações).
      </p>
    </Panel>
  );
}

function LagMini({ d, city, v }: { d: DistrictRow; city?: DistrictRow; v: DistrictVar }) {
  const prof = d.climate[v]?.profile ?? [];
  const cprof = city?.climate[v]?.profile ?? [];
  const rows = prof.map((r, k) => ({ k, r, c: cprof[k] ?? null }));
  const s = d.climate[v];
  return (
    <figure className="ds-mini">
      <figcaption>
        <strong>{short(d.label)}</strong> <span>{d.label.split(' · ')[1]}</span>
        {s && (
          <span className={`ds-mini-rho ${s.tier === 'significativa' ? 'sig' : ''}`}>
            máx. ρ {fmtRho(s.rho)} ({s.lag} sem.)
          </span>
        )}
      </figcaption>
      <ResponsiveContainer width="100%" height={120}>
        <LineChart data={rows} margin={{ top: 6, right: 6, bottom: 0, left: -18 }}>
          <CartesianGrid {...gridProps} />
          <XAxis dataKey="k" {...axisProps} ticks={[0, 4, 8, 12]} />
          <YAxis {...axisProps} domain={[-0.4, 0.4]} ticks={[-0.4, 0, 0.4]} tickFormatter={(t) => fmtRho(t)} />
          <ReferenceLine y={0} stroke={C.reference} />
          <Line dataKey="c" stroke={C.inkSecondary} strokeDasharray="4 3" strokeWidth={1.5} dot={false} isAnimationActive={false} />
          <Line dataKey="r" stroke={C.compare} strokeWidth={2} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </figure>
  );
}
