import { createContext, useContext, useState, ReactNode } from 'react';

export interface GlobalFilters {
  startDate?: string;
  endDate?: string;
  territoryCode?: string;
  source?: string;
  category?: 'meteorology' | 'health' | 'environmental' | 'all';
}

interface FilterContextType {
  filters: GlobalFilters;
  setFilters: (filters: GlobalFilters) => void;
  updateFilter: (key: keyof GlobalFilters, value: string | undefined) => void;
  resetFilters: () => void;
}

const FilterContext = createContext<FilterContextType | undefined>(undefined);

const defaultFilters: GlobalFilters = {
  startDate: undefined,
  endDate: undefined,
  territoryCode: undefined,
  source: undefined,
  category: 'all',
};

export const FilterProvider = ({ children }: { children: ReactNode }) => {
  const [filters, setFiltersState] = useState<GlobalFilters>(defaultFilters);

  const setFilters = (newFilters: GlobalFilters) => {
    setFiltersState(newFilters);
  };

  const updateFilter = (key: keyof GlobalFilters, value: string | undefined) => {
    setFiltersState((prev) => ({ ...prev, [key]: value }));
  };

  const resetFilters = () => {
    setFiltersState(defaultFilters);
  };

  return (
    <FilterContext.Provider value={{ filters, setFilters, updateFilter, resetFilters }}>
      {children}
    </FilterContext.Provider>
  );
};

export const useFilters = () => {
  const context = useContext(FilterContext);
  if (!context) {
    throw new Error('useFilters must be used within a FilterProvider');
  }
  return context;
};
