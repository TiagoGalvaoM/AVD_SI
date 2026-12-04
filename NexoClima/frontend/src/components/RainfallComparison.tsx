import { useMeasurements } from '../hooks/useMeasurements';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  ReferenceLine,
} from 'recharts';

export const RainfallComparison = () => {
  // Dados de previsão (Open-Meteo)
  const { data: forecastData, loading: loadingForecast } = useMeasurements({
    indicator: 'precipitation',
    limit: 500,
  });

  // Dados observados (APAC) - 24h
  const { data: observedData, loading: loadingObserved } = useMeasurements({
    indicator: 'rain_24h_obs',
    limit: 500,
  });

  if (loadingForecast || loadingObserved) {
    return <div className="loading">Carregando comparação de chuva...</div>;
  }

  // Preparar dados de forecast
  const forecastChartData = forecastData
    .map((m) => ({
      time: new Date(m.reference_time).toLocaleString('pt-BR', {
        day: '2-digit',
        month: '2-digit',
        hour: '2-digit',
      }),
      forecast: m.value,
      fullTime: m.reference_time,
    }))
    .reverse();

  // Preparar dados observados
  const observedChartData = observedData
    .map((m) => ({
      time: new Date(m.reference_time).toLocaleString('pt-BR', {
        day: '2-digit',
        month: '2-digit',
        hour: '2-digit',
      }),
      observed: m.value,
      fullTime: m.reference_time,
    }))
    .reverse();

  // Mesclar dados por timestamp
  const mergedData = new Map<string, any>();

  forecastChartData.forEach((item) => {
    mergedData.set(item.time, { time: item.time, forecast: item.forecast, fullTime: item.fullTime });
  });

  observedChartData.forEach((item) => {
    const existing = mergedData.get(item.time);
    if (existing) {
      existing.observed = item.observed;
    } else {
      mergedData.set(item.time, { time: item.time, observed: item.observed, fullTime: item.fullTime });
    }
  });

  const chartData = Array.from(mergedData.values()).sort((a, b) =>
    new Date(a.fullTime).getTime() - new Date(b.fullTime).getTime()
  );

  // Encontrar o índice do ponto mais próximo do momento atual
  const now = new Date();
  const currentIndex = chartData.findIndex((point) => {
    const pointTime = new Date(point.fullTime);
    return pointTime >= now;
  });

  const nowLabel = currentIndex > 0
    ? chartData[currentIndex - 1].time
    : currentIndex === 0
    ? chartData[0].time
    : chartData[chartData.length - 1].time;

  if (chartData.length === 0) {
    return (
      <div className="error">
        Nenhum dado de chuva encontrado. Execute os pipelines Open-Meteo e APAC.
      </div>
    );
  }

  return (
    <div>
      <div style={{ marginBottom: '10px', color: '#ccc', fontSize: '0.9rem' }}>
        <span style={{ color: '#646cff' }}>■</span> Previsão (Open-Meteo) |
        <span style={{ color: '#ffa726' }}> ■</span> Observado APAC (24h) |
        <span style={{ color: '#ff6b6b' }}> ━━</span> Momento Atual
      </div>
      <ResponsiveContainer width="100%" height={400}>
        <LineChart
          data={chartData}
          margin={{ top: 5, right: 30, left: 20, bottom: 5 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#333" />
          <XAxis
            dataKey="time"
            stroke="#999"
            style={{ fontSize: '0.75rem' }}
          />
          <YAxis
            stroke="#999"
            style={{ fontSize: '0.75rem' }}
            label={{ value: 'mm', angle: -90, position: 'insideLeft', fill: '#999' }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#1a1a1a',
              border: '1px solid #444',
              borderRadius: '8px',
            }}
            labelStyle={{ color: '#ccc' }}
          />
          <Legend wrapperStyle={{ color: '#ccc' }} />
          <ReferenceLine
            x={nowLabel}
            stroke="#ff6b6b"
            strokeWidth={2}
            strokeDasharray="5 5"
            label={{
              value: 'AGORA',
              position: 'top',
              fill: '#ff6b6b',
              fontSize: 12,
              fontWeight: 'bold',
            }}
          />
          <Line
            type="monotone"
            dataKey="forecast"
            stroke="#646cff"
            strokeWidth={2}
            dot={{ fill: '#646cff', r: 3 }}
            name="Previsão (Open-Meteo)"
            connectNulls
          />
          <Line
            type="monotone"
            dataKey="observed"
            stroke="#ffa726"
            strokeWidth={2}
            dot={{ fill: '#ffa726', r: 4 }}
            name="Observado APAC (24h)"
            connectNulls
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
};
