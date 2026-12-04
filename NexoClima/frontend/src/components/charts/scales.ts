/**
 * Escala divergente para coeficientes de correlação (ρ): violeta (negativo) ↔ vermelho
 * (positivo), meio cinza-azulado. Saturação total em |ρ| = 0,5. Validada contra o fundo
 * #1e293b (tema escuro).
 */
const NEG = [0x98, 0x87, 0xef];
const POS = [0xeb, 0x62, 0x63];
const MID = [0x2b, 0x37, 0x4b];
export const RHO_FULL = 0.5;

export const divColor = (rho: number | null) => {
  if (rho == null) return 'transparent';
  const t = Math.min(Math.abs(rho) / RHO_FULL, 1);
  const end = rho < 0 ? NEG : POS;
  const c = MID.map((m, i) => Math.round(m + (end[i] - m) * t));
  return `rgb(${c.join(',')})`;
};
