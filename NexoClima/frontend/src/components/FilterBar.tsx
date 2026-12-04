import { useFilters } from '../contexts/FilterContext';
import { useSourcesStatus } from '../hooks/useSourcesStatus';
import { useTerritories } from '../hooks/useTerritories';
import './FilterBar.css';

export const FilterBar = () => {
  const { filters, updateFilter, resetFilters } = useFilters();
  const { data: sources } = useSourcesStatus();
  const { data: territories } = useTerritories();

  // Detectar se estamos em modo epidemiologia (categoria 'health' ou dados antigos)
  const isEpidemiologyMode = filters.category === 'health' || filters.source === 'InfoDengue';

  const getDefaultDates = (preset: string) => {
    const now = new Date();
    const start = new Date();
    const end = new Date();

    if (isEpidemiologyMode) {
      // Para dados epidemiológicos (históricos), não adicionar dias futuros
      // E ajustar para períodos mais antigos
      switch (preset) {
        case '30d':
          start.setDate(now.getDate() - 30);
          break;
        case '90d':
          start.setDate(now.getDate() - 90);
          break;
        case '180d':
          start.setDate(now.getDate() - 180);
          break;
        case '1y':
          start.setFullYear(now.getFullYear() - 1);
          break;
        case '2y':
          start.setFullYear(now.getFullYear() - 2);
          break;
        case '5y':
          start.setFullYear(now.getFullYear() - 5);
          break;
        default:
          return;
      }
      // Fim = hoje (sem forecast)
    } else {
      // Para dados climáticos (forecast), mostrar previsão futura também (7 dias à frente)
      end.setDate(now.getDate() + 7);

      switch (preset) {
        case '7d':
          start.setDate(now.getDate() - 7);
          break;
        case '15d':
          start.setDate(now.getDate() - 15);
          break;
        case '30d':
          start.setDate(now.getDate() - 30);
          break;
        case '90d':
          start.setDate(now.getDate() - 90);
          break;
        case '180d':
          start.setDate(now.getDate() - 180);
          break;
        case '1y':
          start.setFullYear(now.getFullYear() - 1);
          break;
        default:
          return;
      }
    }

    updateFilter('startDate', start.toISOString().split('T')[0]);
    updateFilter('endDate', end.toISOString().split('T')[0]);
  };

  const handleReset = () => {
    resetFilters();
  };

  return (
    <div className="filter-bar">
      <div className="filter-section">
        <h3>🔍 Filtros Globais</h3>

        <div className="filter-controls">
          {/* Período rápido */}
          <div className="filter-group">
            <label>Período:</label>
            <div className="period-buttons">
              {isEpidemiologyMode ? (
                // Botões para dados epidemiológicos (históricos)
                <>
                  <button onClick={() => getDefaultDates('30d')} className="period-btn">30 dias</button>
                  <button onClick={() => getDefaultDates('90d')} className="period-btn">90 dias</button>
                  <button onClick={() => getDefaultDates('180d')} className="period-btn">6 meses</button>
                  <button onClick={() => getDefaultDates('1y')} className="period-btn">1 ano</button>
                  <button onClick={() => getDefaultDates('2y')} className="period-btn">2 anos</button>
                  <button onClick={() => getDefaultDates('5y')} className="period-btn">5 anos</button>
                </>
              ) : (
                // Botões para dados climáticos (forecast)
                <>
                  <button onClick={() => getDefaultDates('7d')} className="period-btn">7 dias</button>
                  <button onClick={() => getDefaultDates('15d')} className="period-btn">15 dias</button>
                  <button onClick={() => getDefaultDates('30d')} className="period-btn">30 dias</button>
                  <button onClick={() => getDefaultDates('90d')} className="period-btn">90 dias</button>
                  <button onClick={() => getDefaultDates('180d')} className="period-btn">6 meses</button>
                  <button onClick={() => getDefaultDates('1y')} className="period-btn">1 ano</button>
                </>
              )}
            </div>
          </div>

          {/* Período customizado */}
          <div className="filter-group">
            <label>Período Personalizado:</label>
            <div className="date-inputs">
              <input
                type="date"
                value={filters.startDate || ''}
                onChange={(e) => updateFilter('startDate', e.target.value || undefined)}
                placeholder="Data inicial"
              />
              <span>até</span>
              <input
                type="date"
                value={filters.endDate || ''}
                onChange={(e) => updateFilter('endDate', e.target.value || undefined)}
                placeholder="Data final"
              />
            </div>
          </div>

          {/* Fonte */}
          <div className="filter-group">
            <label>Fonte de Dados:</label>
            <select
              value={filters.source || ''}
              onChange={(e) => updateFilter('source', e.target.value || undefined)}
            >
              <option value="">Todas as fontes</option>
              {sources.map((source) => (
                <option key={source.source_id} value={source.source_name}>
                  {source.source_name}
                </option>
              ))}
            </select>
          </div>

          {/* Território */}
          <div className="filter-group">
            <label>Território:</label>
            <select
              value={filters.territoryCode || ''}
              onChange={(e) => updateFilter('territoryCode', e.target.value || undefined)}
            >
              <option value="">Todos os territórios</option>
              {territories.map((territory) => (
                <option key={territory.code} value={territory.code}>
                  {territory.name} ({territory.type})
                </option>
              ))}
            </select>
          </div>

          {/* Categoria */}
          <div className="filter-group">
            <label>Categoria:</label>
            <select
              value={filters.category || 'all'}
              onChange={(e) => updateFilter('category', e.target.value as any)}
            >
              <option value="all">Todas as categorias</option>
              <option value="meteorology">🌤️ Meteorologia</option>
              <option value="health">🦟 Saúde/Epidemiologia</option>
              <option value="environmental">🌍 Ambiental</option>
            </select>
          </div>

          {/* Reset */}
          <div className="filter-group">
            <button onClick={handleReset} className="reset-btn">
              🔄 Limpar Filtros
            </button>
          </div>
        </div>

        {/* Resumo dos filtros ativos */}
        <div className="active-filters">
          {filters.startDate && <span className="filter-tag">📅 De: {filters.startDate}</span>}
          {filters.endDate && <span className="filter-tag">📅 Até: {filters.endDate}</span>}
          {filters.source && <span className="filter-tag">📡 Fonte: {filters.source}</span>}
          {filters.territoryCode && (
            <span className="filter-tag">
              📍 Território: {territories.find((t) => t.code === filters.territoryCode)?.name}
            </span>
          )}
          {filters.category !== 'all' && (
            <span className="filter-tag">🏷️ Categoria: {filters.category}</span>
          )}
        </div>
      </div>
    </div>
  );
};
