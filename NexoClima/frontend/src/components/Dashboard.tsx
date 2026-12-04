import { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Bug,
  Cloud,
  CloudRain,
  Database,
  FileText,
  Grid3x3,
  Home,
  Map,
  MapPin,
  Menu,
  Shield,
  TrendingUp,
  Waves,
  X,
  type LucideIcon,
} from 'lucide-react';
import { OverviewDashboard } from './OverviewDashboard';
import { SourcesStatus } from './SourcesStatus';
import { WeatherChart } from './WeatherChart';
import { RainfallComparison } from './RainfallComparison';
import { APACStationsMap } from './APACStationsMap';
import { EpidemiologyDashboard } from './EpidemiologyDashboard';
import { RecifeDistrictsMap } from './RecifeDistrictsMap';
import { RecifeSEDECMap } from './RecifeSEDECMap';
import { ClimateRiskDashboard } from './ClimateRiskDashboard';
import { AnalysisDashboard } from './AnalysisDashboard';
import { ClimateHealthView } from './ClimateHealthView';
import { CorrelationView } from './CorrelationView';
import { BulletinView } from './BulletinView';
import { DistrictClimateView } from './DistrictClimateView';
import { FilterBar } from './FilterBar';
import './Dashboard.css';

type ViewType =
  | 'home'
  | 'climate_health'
  | 'correlations'
  | 'districts'
  | 'bulletin'
  | 'weather'
  | 'epidemiology'
  | 'map'
  | 'sedec'
  | 'climate_risk'
  | 'analysis'
  | 'sources';

interface ViewDef {
  id: ViewType;
  slug: string;
  nav: string;
  title: string;
  subtitle: string;
  Icon: LucideIcon;
  badge?: string;
  /** mostra a barra de filtros globais (só onde algum gráfico a consome) */
  filters?: boolean;
  group: 'Monitoramento' | 'Vigilância' | 'Sistema';
}

const VIEWS: ViewDef[] = [
  { id: 'home', slug: 'visao-geral', nav: 'Visão Geral', title: 'Visão Geral', subtitle: 'Situação atual de clima e doenças em Recife', Icon: Home, group: 'Monitoramento' },
  {
    id: 'climate_health',
    slug: 'chuva-doencas',
    nav: 'Clima × Doenças',
    title: 'Clima × Doenças',
    subtitle: 'Como chuva e temperatura antecipam dengue, chikungunya, zika e leptospirose — e o risco para as próximas semanas',
    Icon: Waves,
    group: 'Monitoramento',
  },
  {
    id: 'correlations',
    slug: 'correlacoes',
    nav: 'Correlações',
    title: 'Correlação clima × doenças',
    subtitle: 'Chuva, temperatura e umidade × casos: defasagem, sazonalidade e significância estatística',
    Icon: Grid3x3,
    group: 'Monitoramento',
  },
  {
    id: 'districts',
    slug: 'distritos',
    nav: 'Distritos × Clima',
    title: 'Clima × arboviroses por distrito sanitário',
    subtitle: 'O mesmo clima se associa de forma diferente aos casos em cada distrito? Notificações 2015–2025 e chuva atual por distrito',
    Icon: Map,
    group: 'Monitoramento',
  },
  {
    id: 'bulletin',
    slug: 'boletim',
    nav: 'Boletim (PDF)',
    title: 'Boletim semanal',
    subtitle: 'Resumo da situação para baixar em PDF ou imprimir',
    Icon: FileText,
    group: 'Monitoramento',
  },
  { id: 'weather', slug: 'clima', nav: 'Clima', title: 'Clima', subtitle: 'Chuva observada (APAC) e previsão (Open-Meteo)', Icon: Cloud, filters: true, group: 'Monitoramento' },
  { id: 'epidemiology', slug: 'saude', nav: 'Saúde', title: 'Saúde · Vigilância de Arboviroses', subtitle: 'Notificações e canal endêmico', Icon: Bug, group: 'Vigilância' },
  { id: 'map', slug: 'mapa-saude', nav: 'Mapa · Saúde', title: 'Mapa por Distrito Sanitário', subtitle: 'Distribuição territorial dos casos', Icon: MapPin, group: 'Vigilância' },
  { id: 'sedec', slug: 'defesa-civil', nav: 'Defesa Civil', title: 'Defesa Civil · Áreas de Risco', subtitle: 'Atendimentos da SEDEC por bairro', Icon: Shield, group: 'Vigilância' },
  { id: 'climate_risk', slug: 'risco-climatico', nav: 'Risco Climático', title: 'Risco Climático', subtitle: 'Vulnerabilidade a eventos extremos de chuva', Icon: CloudRain, group: 'Vigilância' },
  { id: 'analysis', slug: 'estatisticas', nav: 'Anomalias', title: 'Anomalias', subtitle: 'Valores fora do normal para a época: chuva, temperatura e casos', Icon: TrendingUp, filters: true, group: 'Vigilância' },
  { id: 'sources', slug: 'fontes', nav: 'Fontes de Dados', title: 'Fontes de Dados', subtitle: 'Status de coleta de cada pipeline', Icon: Database, group: 'Sistema' },
];

const fromHash = (): ViewType =>
  VIEWS.find((v) => `#/${v.slug}` === window.location.hash)?.id ?? 'home';

export const Dashboard = () => {
  const [activeView, setActiveView] = useState<ViewType>(fromHash);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [selectedIndicator, setSelectedIndicator] = useState<string>('precipitation');

  useEffect(() => {
    const onHash = () => setActiveView(fromHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const go = (id: ViewType) => {
    const v = VIEWS.find((x) => x.id === id)!;
    window.location.hash = `/${v.slug}`;
    setActiveView(id);
    window.scrollTo({ top: 0 });
  };

  const current = VIEWS.find((v) => v.id === activeView)!;
  const groups = [...new Set(VIEWS.map((v) => v.group))];

  return (
    <div className="app-container">
      <aside className={`sidebar ${sidebarOpen ? 'open' : 'closed'}`}>
        <div className="sidebar-header">
          {sidebarOpen && (
            <div className="logo-section">
              <Activity size={28} className="logo-icon" />
              <div className="logo-text">
                <h1>NexoClima</h1>
                <p>Vigidesastres · Recife</p>
              </div>
            </div>
          )}
          <button
            className="sidebar-toggle"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            aria-label={sidebarOpen ? 'Recolher menu' : 'Expandir menu'}
          >
            {sidebarOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>

        <nav className="sidebar-nav">
          {groups.map((g) => (
            <div key={g} className="nav-group">
              {sidebarOpen && <span className="nav-group-label">{g}</span>}
              {VIEWS.filter((v) => v.group === g).map((v) => (
                <button
                  key={v.id}
                  className={`nav-item ${activeView === v.id ? 'active' : ''}`}
                  onClick={() => go(v.id)}
                  title={v.nav}
                  aria-current={activeView === v.id ? 'page' : undefined}
                >
                  <v.Icon size={19} />
                  {sidebarOpen && <span>{v.nav}</span>}
                  {sidebarOpen && v.badge && <em className="nav-badge">{v.badge}</em>}
                </button>
              ))}
            </div>
          ))}
        </nav>

        {sidebarOpen && (
          <div className="sidebar-footer">
            <div className="footer-info">
              <p className="footer-title">Secretaria de Saúde</p>
              <p className="footer-subtitle">Recife · PE</p>
            </div>
          </div>
        )}
      </aside>

      <main className="main-content">
        <header className="top-bar">
          <div className="page-title">
            <h2>{current.title}</h2>
            <p className="page-subtitle">{current.subtitle}</p>
          </div>
        </header>

        {current.filters && <FilterBar />}

        <div className="content-area">
          {activeView === 'home' && <OverviewDashboard onNavigate={go} />}
          {activeView === 'climate_health' && <ClimateHealthView />}
          {activeView === 'correlations' && <CorrelationView />}
          {activeView === 'districts' && <DistrictClimateView />}
          {activeView === 'bulletin' && <BulletinView />}

          {activeView === 'weather' && (
            <div className="dashboard-grid">
              <section className="card full-width">
                <h3 className="card-title">
                  <Cloud size={20} />
                  Estações APAC · chuva observada (24h)
                </h3>
                <APACStationsMap />
              </section>

              <section className="card full-width">
                <h3 className="card-title">
                  <BarChart3 size={20} />
                  Chuva observada × previsão
                </h3>
                <RainfallComparison />
              </section>

              <section className="card full-width">
                <div className="chart-header">
                  <h3 className="card-title">
                    <TrendingUp size={20} />
                    Série temporal · indicadores climáticos
                  </h3>
                  <div className="indicator-selector">
                    <label htmlFor="indicator">Indicador:</label>
                    <select id="indicator" value={selectedIndicator} onChange={(e) => setSelectedIndicator(e.target.value)}>
                      <option value="precipitation">Precipitação</option>
                      <option value="temp_2m">Temperatura</option>
                      <option value="humidity">Umidade</option>
                      <option value="wind_speed">Vento</option>
                    </select>
                  </div>
                </div>
                <WeatherChart indicator={selectedIndicator} />
              </section>
            </div>
          )}

          {activeView === 'epidemiology' && <EpidemiologyDashboard />}
          {activeView === 'map' && <RecifeDistrictsMap />}
          {activeView === 'sedec' && <RecifeSEDECMap />}
          {activeView === 'climate_risk' && <ClimateRiskDashboard />}
          {activeView === 'analysis' && <AnalysisDashboard />}

          {activeView === 'sources' && (
            <div className="dashboard-grid">
              <section className="card full-width">
                <h3 className="card-title">
                  <Database size={20} />
                  Status das fontes de dados
                </h3>
                <SourcesStatus />
              </section>
            </div>
          )}
        </div>

        <footer className="dashboard-footer">
          <p>NexoClima · InfoDengue (Fiocruz) · Open-Meteo / ERA5 · APAC · Dados Abertos Recife · SEDEC</p>
        </footer>
      </main>
    </div>
  );
};
