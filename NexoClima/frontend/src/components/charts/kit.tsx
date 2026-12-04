/**
 * Kit visual compartilhado pelos gráficos do NexoClima.
 *
 * Paleta validada (dataviz validate_palette.js) contra a superfície dos cards
 * (#1e293b, modo escuro): categórica 3 slots all-pairs PASS; rampa ordinal de
 * chuva PASS. Identidades fixas em todo o app:
 *   chuva = azul · casos = laranja · série de comparação = aqua
 */
import { ReactNode } from 'react';
import { AlertOctagon, AlertTriangle, CheckCircle2, HelpCircle, MinusCircle } from 'lucide-react';
import type { RiskLevel } from '../../types/climateHealth';

export const C = {
  surface: '#1e293b',
  rain: '#338ced',
  cases: '#e76624',
  compare: '#00a888',
  temp: '#d28e05', // temperatura (slot 4 da paleta, passo escuro)
  // rampa ordinal de chuva (seco → chuvoso)
  rainDry: '#2370cd',
  rainNormal: '#519ced',
  rainWet: '#b6d5f8',
  ink: '#e2e8f0',
  inkSecondary: '#94a3b8',
  inkMuted: '#64748b',
  grid: '#2c3a4f',
  axis: '#475569',
  reference: '#94a3b8',
} as const;

export const STATUS: Record<RiskLevel, { color: string; label: string; Icon: typeof CheckCircle2 }> = {
  baixo: { color: '#0aac23', label: 'Abaixo do esperado', Icon: CheckCircle2 },
  esperado: { color: '#94a3b8', label: 'Dentro do esperado', Icon: MinusCircle },
  alerta: { color: '#fbb315', label: 'Alerta', Icon: AlertTriangle },
  epidemia: { color: '#dc3c3d', label: 'Acima do canal endêmico', Icon: AlertOctagon },
  indefinido: { color: '#64748b', label: 'Indefinido', Icon: HelpCircle },
};

export const axisProps = {
  stroke: C.axis,
  tick: { fill: C.inkSecondary, fontSize: 12 },
  tickLine: false,
  axisLine: { stroke: C.axis },
} as const;

export const gridProps = { stroke: C.grid, vertical: false } as const;

// ------------------------------------------------------------------ formatos
const nf0 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 });

export const fmt = (v: number | null | undefined, digits: 0 | 1 | 2 = 0) =>
  v == null || Number.isNaN(v) ? '—' : [nf0, nf1, nf2][digits].format(v);

export const fmtCompact = (v: number) =>
  Math.abs(v) >= 10000 ? `${nf0.format(v / 1000)} mil` : nf0.format(v);

export const parseDay = (iso: string) => new Date(`${iso}T12:00:00`);

export const fmtDate = (iso: string, opts: Intl.DateTimeFormatOptions = { day: '2-digit', month: '2-digit' }) =>
  parseDay(iso).toLocaleDateString('pt-BR', opts);

export const fmtWeekRange = (iso: string) => {
  const s = parseDay(iso);
  const e = new Date(s.getTime() + 6 * 864e5);
  const o: Intl.DateTimeFormatOptions = { day: '2-digit', month: '2-digit' };
  return `${s.toLocaleDateString('pt-BR', o)}–${e.toLocaleDateString('pt-BR', o)}`;
};

export const fmtPct = (v: number) => `${v > 0 ? '+' : ''}${nf0.format(v)}%`;

// ------------------------------------------------------------------ tooltip
export interface TooltipRow {
  key: string;
  label: string;
  value: string;
  color: string;
  dashed?: boolean;
  band?: boolean;
}

/** Tooltip: valor em destaque, rótulo secundário, chave em traço da cor da série. */
export const ChartTooltip = ({ title, rows }: { title: string; rows: TooltipRow[] }) => (
  <div className="viz-tooltip">
    <div className="viz-tooltip-title">{title}</div>
    {rows.map((r) => (
      <div className="viz-tooltip-row" key={r.key}>
        <span
          className={`viz-key ${r.dashed ? 'dashed' : ''} ${r.band ? 'band' : ''}`}
          style={{ ['--key' as string]: r.color }}
        />
        <strong>{r.value}</strong>
        <span className="viz-tooltip-label">{r.label}</span>
      </div>
    ))}
  </div>
);

// ------------------------------------------------------------------ legenda
export interface LegendItem {
  label: string;
  color: string;
  kind: 'line' | 'dashed' | 'bar' | 'band';
}

export const Legend = ({ items }: { items: LegendItem[] }) => (
  <ul className="viz-legend">
    {items.map((i) => (
      <li key={i.label}>
        <span className={`viz-key ${i.kind}`} style={{ ['--key' as string]: i.color }} />
        {i.label}
      </li>
    ))}
  </ul>
);

// ------------------------------------------------------------------ status
export const RiskBadge = ({ level, size = 'md' }: { level: RiskLevel; size?: 'sm' | 'md' }) => {
  const s = STATUS[level] ?? STATUS.indefinido;
  return (
    <span className={`risk-badge ${size}`} style={{ ['--status' as string]: s.color }}>
      <s.Icon size={size === 'sm' ? 13 : 15} aria-hidden />
      {s.label}
    </span>
  );
};

// ------------------------------------------------------------------ blocos
export const StatTile = ({
  label,
  value,
  unit,
  detail,
  children,
}: {
  label: string;
  value: string;
  unit?: string;
  detail?: ReactNode;
  children?: ReactNode;
}) => (
  <div className="stat-tile">
    <span className="stat-label">{label}</span>
    <span className="stat-value">
      {value}
      {unit && <small>{unit}</small>}
    </span>
    {detail && <span className="stat-detail">{detail}</span>}
    {children}
  </div>
);

export const Panel = ({
  title,
  subtitle,
  actions,
  children,
  className = '',
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) => (
  <section className={`panel ${className}`}>
    <header className="panel-header">
      <div>
        <h3>{title}</h3>
        {subtitle && <p className="panel-subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="panel-actions">{actions}</div>}
    </header>
    {children}
  </section>
);

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  ariaLabel,
}: {
  value: T;
  options: { value: T; label: string; disabled?: boolean }[];
  onChange: (v: T) => void;
  ariaLabel: string;
}) {
  return (
    <div className="segmented" role="radiogroup" aria-label={ariaLabel}>
      {options.map((o) => (
        <button
          key={o.value}
          role="radio"
          aria-checked={value === o.value}
          className={value === o.value ? 'active' : ''}
          disabled={o.disabled}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
