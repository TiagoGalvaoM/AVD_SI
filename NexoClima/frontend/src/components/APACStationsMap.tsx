import { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Popup, Circle } from 'react-leaflet';
import { Icon } from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useMeasurements } from '../hooks/useMeasurements';

// Fix Leaflet default icon issue with Vite
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';

delete (Icon.Default.prototype as any)._getIconUrl;
Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
});

interface StationData {
  name: string;
  latitude: number;
  longitude: number;
  municipality: string;
  value: number;
  unit: string;
  time: string;
}

export const APACStationsMap = () => {
  const [stations, setStations] = useState<StationData[]>([]);

  // Buscar dados APAC 24h
  const { data, loading, error } = useMeasurements({
    indicator: 'rain_24h_obs',
    limit: 500,
  });

  useEffect(() => {
    if (data && data.length > 0) {
      // Agrupar por estação (nome) e pegar a medição mais recente de cada uma
      const stationMap = new Map<string, StationData>();

      data.forEach((measurement) => {
        const metadata = measurement.metadata as any;
        if (metadata?.station_name && metadata?.latitude && metadata?.longitude) {
          const existing = stationMap.get(metadata.station_name);

          // Manter apenas a mais recente
          if (!existing || new Date(measurement.reference_time) > new Date(existing.time)) {
            stationMap.set(metadata.station_name, {
              name: metadata.station_name,
              latitude: parseFloat(metadata.latitude),
              longitude: parseFloat(metadata.longitude),
              municipality: metadata.municipality || 'N/A',
              value: measurement.value,
              unit: measurement.unit,
              time: measurement.reference_time,
            });
          }
        }
      });

      setStations(Array.from(stationMap.values()));
    }
  }, [data]);

  if (loading) {
    return <div className="loading">Carregando mapa de estações...</div>;
  }

  if (error) {
    return <div className="error">Erro ao carregar estações: {error}</div>;
  }

  if (stations.length === 0) {
    return (
      <div className="error">
        Nenhuma estação APAC encontrada. Execute o pipeline APAC primeiro.
      </div>
    );
  }

  // Centro inicial: Recife
  const center: [number, number] = [-8.05, -34.9];

  // Função para definir cor baseada na quantidade de chuva
  const getRainfallColor = (value: number): string => {
    if (value === 0) return '#90EE90'; // Verde claro - sem chuva
    if (value < 10) return '#FFD700'; // Amarelo - chuva leve
    if (value < 25) return '#FFA500'; // Laranja - chuva moderada
    if (value < 50) return '#FF6347'; // Vermelho claro - chuva forte
    return '#8B0000'; // Vermelho escuro - chuva muito forte
  };

  return (
    <div>
      <div style={{ marginBottom: '10px', color: '#ccc', fontSize: '0.9rem' }}>
        {stations.length} estações APAC ativas |
        <span style={{ color: '#90EE90' }}> ● </span>Sem chuva |
        <span style={{ color: '#FFD700' }}> ● </span>&lt;10mm |
        <span style={{ color: '#FFA500' }}> ● </span>&lt;25mm |
        <span style={{ color: '#FF6347' }}> ● </span>&lt;50mm |
        <span style={{ color: '#8B0000' }}> ● </span>&gt;50mm
      </div>

      <MapContainer
        center={center}
        zoom={8}
        style={{ height: '500px', width: '100%', borderRadius: '8px' }}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {stations.map((station, index) => (
          <Circle
            key={index}
            center={[station.latitude, station.longitude]}
            radius={5000}
            pathOptions={{
              fillColor: getRainfallColor(station.value),
              fillOpacity: 0.6,
              color: getRainfallColor(station.value),
              weight: 2,
            }}
          >
            <Popup>
              <div style={{ minWidth: '200px' }}>
                <h3 style={{ margin: '0 0 8px 0', color: '#333' }}>{station.name}</h3>
                <p style={{ margin: '4px 0', color: '#666' }}>
                  <strong>Município:</strong> {station.municipality}
                </p>
                <p style={{ margin: '4px 0', color: '#666' }}>
                  <strong>Chuva 24h:</strong>{' '}
                  <span style={{ color: getRainfallColor(station.value), fontWeight: 'bold' }}>
                    {station.value.toFixed(1)} {station.unit}
                  </span>
                </p>
                <p style={{ margin: '4px 0', color: '#666', fontSize: '0.85rem' }}>
                  <strong>Última leitura:</strong>{' '}
                  {new Date(station.time).toLocaleString('pt-BR')}
                </p>
                <p style={{ margin: '4px 0', color: '#999', fontSize: '0.8rem' }}>
                  Lat: {station.latitude.toFixed(4)}, Lon: {station.longitude.toFixed(4)}
                </p>
              </div>
            </Popup>
          </Circle>
        ))}
      </MapContainer>
    </div>
  );
};
