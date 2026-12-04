import { useState, useEffect } from 'react';
import { measurementsApi } from '../services/api';
import { Measurement } from '../types';
import { useFilters } from '../contexts/FilterContext';

interface UseMeasurementsParams {
  indicator?: string;
  limit?: number;
  ignoreGlobalFilters?: boolean; // Para casos onde não queremos aplicar filtros globais
}

export const useMeasurements = ({
  indicator,
  limit = 100,
  ignoreGlobalFilters = false
}: UseMeasurementsParams = {}) => {
  const [data, setData] = useState<Measurement[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { filters } = useFilters();

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        setError(null);

        const params: any = { indicator, limit };

        // Aplicar filtros globais se não for ignorado
        if (!ignoreGlobalFilters) {
          if (filters.source) params.source = filters.source;
          if (filters.startDate) params.start = filters.startDate;
          if (filters.endDate) params.end = filters.endDate;
        }

        const measurements = await measurementsApi.getAll(params);
        setData(measurements);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Erro ao buscar medições');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [indicator, limit, filters.source, filters.startDate, filters.endDate, ignoreGlobalFilters]);

  return { data, loading, error };
};
