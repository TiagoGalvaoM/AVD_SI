import { useCallback, useEffect, useState } from 'react';
import { MapPin, AlertTriangle, Shield } from 'lucide-react';
import { MapContainer, TileLayer, CircleMarker, Popup, useMap } from 'react-leaflet';
import { LatLngExpression } from 'leaflet';
import 'leaflet/dist/leaflet.css';

interface NeighborhoodData {
  neighborhood: string;
  total_atendimentos: number;
  risk_level: string[];
  months_count: number;
  avg_per_month: number;
  period: string;
}

interface SEDECResponse {
  source: string;
  risk_level_filter: string;
  period: string;
  total_neighborhoods: number;
  neighborhoods: NeighborhoodData[];
}

// Coordenadas aproximadas dos principais bairros de Recife com mais atendimentos SEDEC
const NEIGHBORHOOD_COORDS: Record<string, LatLngExpression> = {
  'Nova Descoberta': [-8.0352, -34.9052],
  'Cohab': [-8.1467, -34.9289],
  'Dois Unidos': [-8.0415, -34.9123],
  'Varzea': [-8.0528, -34.9450],
  'Vasco da Gama ': [-8.1189, -34.9497],
  'Macaxeira ': [-8.0176, -34.9144],
  'Alto Jose Bonifacio ': [-8.0305, -34.9195],
  'Guabiraba': [-8.0120, -34.9050],
  'Agua Fria': [-7.9969, -34.9269],
  'Passarinho': [-8.0180, -34.9080],
  'Ibura': [-8.1377, -34.9389],
  'Arruda': [-8.0020, -34.9100],
  'Mustardinha': [-8.0580, -34.9350],
  'Afogados': [-8.1050, -34.9150],
  'Cordeiro': [-8.0420, -34.9250],
  'Torroes': [-8.0480, -34.9320],
  'Morro da Conceicao': [-8.0890, -34.9230],
  'Linha do Tiro': [-8.0650, -34.9280],
};

function SetMapView({ center }: { center: LatLngExpression }) {
  const map = useMap();
  map.setView(center, 12);
  return null;
}

export const RecifeSEDECMap = () => {
  const [neighborhoodData, setNeighborhoodData] = useState<SEDECResponse | null>(null);
  const [selectedRiskLevel, setSelectedRiskLevel] = useState<string>('Todos');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const RECIFE_CENTER: LatLngExpression = [-8.0476, -34.8770];

  const fetchSEDECData = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const riskParam = selectedRiskLevel !== 'Todos' ? `&risk_level=${selectedRiskLevel}` : '';
      const response = await fetch(
        `/api/v1/geography/sedec/neighborhoods?top_n=20${riskParam}`
      );

      if (!response.ok) {
        throw new Error('Erro ao buscar dados da SEDEC');
      }

      const data = await response.json();
      setNeighborhoodData(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro desconhecido');
    } finally {
      setLoading(false);
    }
  }, [selectedRiskLevel]);

  useEffect(() => {
    fetchSEDECData();
  }, [fetchSEDECData]);


  const getCircleRadius = (atendimentos: number): number => {
    // Raio baseado no número de atendimentos
    return Math.max(300, Math.sqrt(atendimentos) * 15);
  };

  const getCircleColor = (riskLevels: string[]): string => {
    // Cor baseada no maior nível de risco presente
    if (riskLevels.includes('R4')) return '#dc2626'; // Vermelho (Alto)
    if (riskLevels.includes('R3') || riskLevels.includes('r3')) return '#f59e0b'; // Laranja (Médio)
    if (riskLevels.includes('R2')) return '#eab308'; // Amarelo (Baixo)
    return '#6b7280'; // Cinza (R1 ou desconhecido)
  };

  const getRiskLabel = (riskLevels: string[]): string => {
    if (riskLevels.includes('R4')) return 'Alto (R4)';
    if (riskLevels.includes('R3') || riskLevels.includes('r3')) return 'Médio (R3)';
    if (riskLevels.includes('R2')) return 'Baixo (R2)';
    return 'Baixo (R1)';
  };

  return (
    <div className="dashboard-grid">
      {/* Header */}
      <section className="card" style={{ gridColumn: '1 / -1' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h2 style={{ marginBottom: '8px', color: '#e0e0e0' }}>
              <Shield size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Áreas de Risco - SEDEC Recife
            </h2>
            <p style={{ fontSize: '0.85rem', color: '#b0b0b0', margin: 0 }}>
              📊 Fonte: <strong style={{ color: '#d0d0d0' }}>Secretaria de Defesa Civil do Recife</strong> |
              📅 Período: <strong style={{ color: '#d0d0d0' }}>2024</strong> |
              📍 Dados: <strong style={{ color: '#d0d0d0' }}>Atendimentos por Bairro</strong>
            </p>
          </div>
        </div>
      </section>

      {/* Filtros */}
      <section className="card" style={{ gridColumn: '1 / -1', padding: '12px 24px' }}>
        <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
          <span style={{ fontSize: '0.9rem', color: '#d0d0d0', marginRight: '8px' }}>
            Filtrar por Risco:
          </span>
          {['Todos', 'R2', 'R3', 'R4'].map((risk) => (
            <button
              key={risk}
              onClick={() => setSelectedRiskLevel(risk)}
              style={{
                padding: '8px 16px',
                borderRadius: '6px',
                border: selectedRiskLevel === risk ? '2px solid #4fc3f7' : '1px solid #444',
                backgroundColor: selectedRiskLevel === risk ? '#1a3a4a' : '#2a2a2a',
                color: selectedRiskLevel === risk ? '#4fc3f7' : '#d0d0d0',
                cursor: 'pointer',
                fontSize: '0.85rem',
                fontWeight: selectedRiskLevel === risk ? 'bold' : 'normal',
                transition: 'all 0.2s',
              }}
            >
              {risk === 'Todos' ? 'Todos' : risk === 'R2' ? 'Baixo (R2)' : risk === 'R3' ? 'Médio (R3)' : 'Alto (R4)'}
            </button>
          ))}
        </div>
      </section>

      {/* Mapa */}
      <section className="card" style={{ gridColumn: '1 / -1', minHeight: '600px' }}>
        <h3 style={{ color: '#e0e0e0', marginBottom: '16px' }}>
          <MapPin size={18} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
          Mapa de Atendimentos da Defesa Civil por Bairro
        </h3>

        {loading ? (
          <div style={{ textAlign: 'center', padding: '40px', color: '#b0b0b0' }}>
            Carregando dados do mapa...
          </div>
        ) : error ? (
          <div style={{ textAlign: 'center', padding: '40px', color: '#ff6b6b' }}>
            Erro: {error}
          </div>
        ) : !neighborhoodData || neighborhoodData.neighborhoods.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '40px', color: '#ffa726' }}>
            Nenhum dado disponível para o filtro selecionado.
          </div>
        ) : (
          <>
            <MapContainer
              center={RECIFE_CENTER}
              zoom={12}
              style={{ height: '500px', width: '100%', borderRadius: '8px' }}
            >
              <SetMapView center={RECIFE_CENTER} />
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />

              {neighborhoodData.neighborhoods.map((neighborhood, idx) => {
                const coords = NEIGHBORHOOD_COORDS[neighborhood.neighborhood];
                if (!coords) return null;

                const radius = getCircleRadius(neighborhood.total_atendimentos);
                const color = getCircleColor(neighborhood.risk_level);
                const riskLabel = getRiskLabel(neighborhood.risk_level);

                return (
                  <CircleMarker
                    key={idx}
                    center={coords}
                    radius={radius / 50} // Ajustar escala para leaflet
                    pathOptions={{
                      fillColor: color,
                      fillOpacity: 0.5,
                      color: color,
                      weight: 2,
                    }}
                  >
                    <Popup>
                      <div style={{ minWidth: '200px' }}>
                        <h4 style={{ margin: '0 0 8px 0', color: '#1a1a1a' }}>
                          {neighborhood.neighborhood}
                        </h4>
                        <p style={{ margin: '4px 0', fontSize: '0.9rem', color: '#333' }}>
                          <strong>Total de Atendimentos:</strong> {neighborhood.total_atendimentos}
                        </p>
                        <p style={{ margin: '4px 0', fontSize: '0.9rem', color: '#333' }}>
                          <strong>Média/Mês:</strong> {neighborhood.avg_per_month.toFixed(1)}
                        </p>
                        <p style={{ margin: '4px 0', fontSize: '0.9rem', color: '#333' }}>
                          <strong>Nível de Risco:</strong> <span style={{ color }}>{riskLabel}</span>
                        </p>
                        <p style={{ margin: '4px 0', fontSize: '0.85rem', color: '#666' }}>
                          {neighborhood.period}
                        </p>
                      </div>
                    </Popup>
                  </CircleMarker>
                );
              })}
            </MapContainer>

            {/* Legenda */}
            <div style={{ marginTop: '16px', display: 'flex', gap: '16px', justifyContent: 'center', flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <div style={{ width: '16px', height: '16px', borderRadius: '50%', backgroundColor: '#dc2626' }} />
                <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Risco Alto (R4)</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <div style={{ width: '16px', height: '16px', borderRadius: '50%', backgroundColor: '#f59e0b' }} />
                <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Risco Médio (R3)</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <div style={{ width: '16px', height: '16px', borderRadius: '50%', backgroundColor: '#eab308' }} />
                <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Risco Baixo (R2)</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <div style={{ width: '16px', height: '16px', borderRadius: '50%', backgroundColor: '#6b7280' }} />
                <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Risco Mínimo (R1)</span>
              </div>
            </div>

            <p style={{ fontSize: '0.75rem', color: '#888', marginTop: '12px', textAlign: 'center' }}>
              <AlertTriangle size={14} style={{ verticalAlign: 'middle' }} />
              {' '}Tamanho dos círculos proporcional ao número de atendimentos. Dados de 2024.
            </p>
          </>
        )}
      </section>

      {/* Top 10 Bairros */}
      <section className="card" style={{ gridColumn: '1 / -1' }}>
        <h3 style={{ color: '#e0e0e0', marginBottom: '16px' }}>
          Top 10 Bairros com Mais Atendimentos da Defesa Civil
        </h3>

        {neighborhoodData && neighborhoodData.neighborhoods.length > 0 ? (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.9rem' }}>
              <thead>
                <tr style={{ borderBottom: '2px solid #444' }}>
                  <th style={{ padding: '12px', textAlign: 'left', color: '#d0d0d0' }}>#</th>
                  <th style={{ padding: '12px', textAlign: 'left', color: '#d0d0d0' }}>Bairro</th>
                  <th style={{ padding: '12px', textAlign: 'center', color: '#d0d0d0' }}>Total</th>
                  <th style={{ padding: '12px', textAlign: 'center', color: '#d0d0d0' }}>Média/Mês</th>
                  <th style={{ padding: '12px', textAlign: 'center', color: '#d0d0d0' }}>Risco Máximo</th>
                  <th style={{ padding: '12px', textAlign: 'left', color: '#d0d0d0' }}>Período</th>
                </tr>
              </thead>
              <tbody>
                {neighborhoodData.neighborhoods.slice(0, 10).map((n, idx) => (
                  <tr key={idx} style={{ borderBottom: '1px solid #333' }}>
                    <td style={{ padding: '12px', color: '#b0b0b0' }}>{idx + 1}</td>
                    <td style={{ padding: '12px', color: '#e0e0e0', fontWeight: 'bold' }}>{n.neighborhood}</td>
                    <td style={{ padding: '12px', textAlign: 'center', color: '#4fc3f7', fontWeight: 'bold' }}>
                      {n.total_atendimentos}
                    </td>
                    <td style={{ padding: '12px', textAlign: 'center', color: '#d0d0d0' }}>
                      {n.avg_per_month.toFixed(1)}
                    </td>
                    <td style={{ padding: '12px', textAlign: 'center' }}>
                      <span style={{
                        padding: '4px 8px',
                        borderRadius: '4px',
                        backgroundColor: getCircleColor(n.risk_level),
                        color: '#fff',
                        fontSize: '0.8rem',
                        fontWeight: 'bold'
                      }}>
                        {getRiskLabel(n.risk_level)}
                      </span>
                    </td>
                    <td style={{ padding: '12px', color: '#b0b0b0', fontSize: '0.85rem' }}>{n.period}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p style={{ textAlign: 'center', color: '#888' }}>Nenhum dado disponível</p>
        )}
      </section>
    </div>
  );
};
