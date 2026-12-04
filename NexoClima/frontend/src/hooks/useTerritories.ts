import { useState, useEffect } from 'react';
import { territoriesApi } from '../services/api';
import { Territory } from '../types';

export const useTerritories = () => {
  const [data, setData] = useState<Territory[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        setError(null);
        const territories = await territoriesApi.getAll();
        setData(territories);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Erro ao buscar territórios');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, []);

  return { data, loading, error };
};
