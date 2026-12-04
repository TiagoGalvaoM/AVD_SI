import { useEffect, useMemo, useState } from 'react';
import { GeoJSON, MapContainer, TileLayer } from 'react-leaflet';
import type { Feature, FeatureCollection, Geometry } from 'geojson';
import type { Layer, PathOptions } from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Info } from 'lucide-react';
import { Panel, Segmented, StatTile, fmt } from './charts/kit';
import './ClimateHealth.css';

type DiseaseType = 'dengue' | 'chikungunya' | 'zika';
type Weeks = '4' | '8' | '13';

interface DistrictData {
  district_code: string;
  district_name: string;
  ds_number: number | null;
  total_cases: number;
  weeks_count: number;
  avg_cases_per_week: number;
}

interface DistrictResponse {
  districts: DistrictData[];
  epiweek_range: [string, string] | null;
}

interface NeighborhoodData {
  neighborhood: string;
  total_cases: number;
}

// Rampa sequencial (laranja = casos), validada no fundo escuro do mapa: baixo → alto
const RAMP = ['#9a4214', '#c45418', '#e8702c', '#f59a62', '#fcc9a3'];
const NO_DATA = '#475569';
const RECIFE_CENTER: [number, number] = [-8.04, -34.93];

const fmtSE = (se: string) => `SE ${Number(se.slice(4))}/${se.slice(0, 4)}`;
const titleCase = (s: string) =>
  s.toLowerCase().replace(/(^|\s)(\p{L})/gu, (_m, a, b) => a + b.toUpperCase()).replace(/\b(Do|Da|De|Dos|Das)\b/g, (w) => w.toLowerCase());

export const RecifeDistrictsMap = () => {
  const [disease, setDisease] = useState<DiseaseType>('dengue');
  const [weeks, setWeeks] = useState<Weeks>('4');
  const [data, setData] = useState<DistrictResponse | null>(null);
  const [neighborhoods, setNeighborhoods] = useState<NeighborhoodData[]>([]);
  const [geo, setGeo] = useState<FeatureCollection | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetch('/recife_districts.geojson')
      .then((r) => r.json())
      .then(setGeo)
      .catch(() => setError('Não foi possível carregar os limites dos distritos'));
  }, []);

  useEffect(() => {
    setLoading(true);
    const q = `disease=${disease}&limit_weeks=${weeks}`;
    Promise.all([
      fetch(`/api/v1/geography/districts/recife?${q}`).then((r) => r.json()),
      fetch(`/api/v1/geography/neighborhoods/recife?${q}&top_n=10`).then((r) => r.json()),
    ])
      .then(([d, n]) => {
        setData(d);
        setNeighborhoods(n.neighborhoods ?? []);
        setError(null);
      })
      .catch(() => setError('Erro ao buscar casos por distrito'))
      .finally(() => setLoading(false));
  }, [disease, weeks]);

  const byDS = useMemo(() => new Map((data?.districts ?? []).map((d) => [d.ds_number, d])), [data]);
  const total = (data?.districts ?? []).reduce((a, d) => a + d.total_cases, 0);
  const max = Math.max(1, ...(data?.districts ?? []).map((d) => d.total_cases));
  // 5 classes de largura igual entre 0 e o máximo do período
  const bin = (v: number) => Math.min(RAMP.length - 1, Math.floor((v / max) * RAMP.length));
  const binEdges = RAMP.map((_, i) => [Math.round((i * max) / RAMP.length), Math.round(((i + 1) * max) / RAMP.length)]);

  const style = (f?: Feature<Geometry, any>): PathOptions => {
    const d = byDS.get(f?.properties?.cdistscodi);
    return {
      fillColor: d ? RAMP[bin(d.total_cases)] : NO_DATA,
      fillOpacity: 0.75,
      color: '#0f172a',
      weight: 2,
    };
  };

  const onEach = (f: Feature<Geometry, any>, layer: Layer) => {
    const d = byDS.get(f.properties?.cdistscodi);
    const name = d?.district_name ?? `DS ${f.properties?.cdistscodi}`;
    const label = document.createElement('span');
    label.textContent = `${name.split(' · ')[0]}\n${d ? fmt(d.total_cases) : '—'}`;
    (layer as any).bindTooltip(label, { permanent: true, direction: 'center', className: 'ds-label' });
    const detail = document.createElement('div');
    const strong = document.createElement('strong');
    strong.textContent = name;
    detail.append(strong, document.createElement('br'));
    detail.append(
      d
        ? `${fmt(d.total_cases)} notificações (${fmt((d.total_cases / Math.max(total, 1)) * 100)}% da cidade) · ${fmt(d.avg_cases_per_week, 1)}/semana`
        : 'Sem notificações no período',
    );
    (layer as any).bindPopup(detail);
    layer.on({
      mouseover: (e: any) => e.target.setStyle({ weight: 3, color: '#e2e8f0' }),
      mouseout: (e: any) => e.target.setStyle(style(f)),
    });
  };

  const range = data?.epiweek_range;
  const ranked = [...(data?.districts ?? [])].sort((a, b) => b.total_cases - a.total_cases);
  const topN = neighborhoods[0]?.total_cases ?? 1;

  return (
    <div className="ch-view">
      <div className="ch-toolbar">
        <Segmented<DiseaseType>
          ariaLabel="Doença"
          value={disease}
          onChange={setDisease}
          options={[
            { value: 'dengue', label: 'Dengue' },
            { value: 'chikungunya', label: 'Chikungunya' },
            { value: 'zika', label: 'Zika' },
          ]}
        />
        <Segmented<Weeks>
          ariaLabel="Período"
          value={weeks}
          onChange={setWeeks}
          options={[
            { value: '4', label: 'Últimas 4 SE' },
            { value: '8', label: '8 SE' },
            { value: '13', label: '13 SE' },
          ]}
        />
      </div>

      <div className="ch-note">
        <Info size={16} />
        <span>
          Notificações por distrito de residência — microdados do SINAN publicados no Portal de Dados Abertos do Recife
          (atualização trimestral). {range ? `Período exibido: ${fmtSE(range[0])} a ${fmtSE(range[1])}.` : ''} Para a
          situação atual da cidade, veja <a href="#/chuva-doencas">Chuva × Doenças</a> (InfoDengue, semanal).
        </span>
      </div>

      {error && <div className="ch-error">{error}</div>}

      <div className="stat-row">
        <StatTile label="Notificações no período" value={fmt(total)} detail={range ? `${fmtSE(range[0])} – ${fmtSE(range[1])}` : undefined} />
        <StatTile
          label="Distrito com mais notificações"
          value={ranked[0]?.district_name.split(' · ')[0] ?? '—'}
          detail={ranked[0] ? `${fmt(ranked[0].total_cases)} (${fmt((ranked[0].total_cases / Math.max(total, 1)) * 100)}% do total)` : undefined}
        />
        <StatTile
          label="Bairro com mais notificações"
          value={neighborhoods[0] ? titleCase(neighborhoods[0].neighborhood) : '—'}
          detail={neighborhoods[0] ? `${fmt(neighborhoods[0].total_cases)} notificações` : undefined}
        />
      </div>

      <div className={`map-layout ${loading ? 'is-refreshing' : ''}`}>
        <Panel title="Notificações por Distrito Sanitário" subtitle="Clique em um distrito para detalhes. Cor: total de notificações no período (5 faixas).">
          <div className="map-frame">
            <MapContainer center={RECIFE_CENTER} zoom={11} style={{ height: 520, width: '100%' }} scrollWheelZoom={false}>
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                className="dark-tiles"
              />
              {geo && data && (
                <GeoJSON key={`${disease}-${weeks}-${total}`} data={geo} style={style} onEachFeature={onEach} />
              )}
            </MapContainer>
          </div>
          <div className="ramp-legend" aria-label="Legenda de cores">
            {RAMP.map((c, i) => (
              <span key={c}>
                <i style={{ background: c }} />
                {binEdges[i][0]}–{binEdges[i][1]}
              </span>
            ))}
            <span>
              <i style={{ background: NO_DATA }} />
              sem dados
            </span>
          </div>
        </Panel>

        <div className="map-side">
          <Panel title="Ranking dos distritos">
            <ul className="bar-list">
              {ranked.map((d) => (
                <li key={d.district_code}>
                  <span className="bar-label">{d.district_name}</span>
                  <span className="bar-track">
                    <span className="bar-fill" style={{ width: `${(d.total_cases / max) * 100}%` }} />
                  </span>
                  <span className="bar-value">{fmt(d.total_cases)}</span>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel title="Bairros com mais notificações">
            <ul className="bar-list">
              {neighborhoods.map((n) => (
                <li key={n.neighborhood}>
                  <span className="bar-label">{titleCase(n.neighborhood)}</span>
                  <span className="bar-track">
                    <span className="bar-fill" style={{ width: `${(n.total_cases / topN) * 100}%` }} />
                  </span>
                  <span className="bar-value">{fmt(n.total_cases)}</span>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>
    </div>
  );
};
