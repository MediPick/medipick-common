export type StatsPeriod = 'today' | '7d' | 'month' | 'year';

export interface PeriodMetricsDto {
  revenue: number;
  orders: number;
  avgBasket: number;
  grossRevenue?: number;
  discountAmount?: number;
  refundAmount?: number;
  counterCashAmount?: number;
  onlinePayoutAmount?: number;
  rxOrdersCount?: number;
  otcOrdersCount?: number;
  mixedOrdersCount?: number;
  attachRate?: number | null;
  quoteAcceptanceRate: number | null;
  avgQuoteTurnaroundMinutes: number | null;
  avgPrepMinutes: number | null;
  onTimeRate: number | null;
}

export interface DrugClassBreakdownDto {
  pomRevenue: number;
  nonRxRevenue: number;
  customRevenue: number;
  pomUnits: number;
  nonRxUnits: number;
  customUnits: number;
  rxWorkflowOrdersCount: number;
  rxWorkflowWithPomCount: number;
}

export interface StatsDto {
  period: StatsPeriod;
  rangeStart: string;
  rangeEnd: string;
  current: PeriodMetricsDto;
  previousPeriod: PeriodMetricsDto;
  lastYear: PeriodMetricsDto;
  targets: Record<string, number>;
  payoutAmount: number;
  payoutDate: string;
  categories: { name: string; percent: number; amount: number }[];
  points: {
    label: string;
    fullLabel: string;
    value: number;
    rxValue?: number;
    otcValue?: number;
    mixedOrdersCount?: number;
    ordersCount?: number;
  }[];
  rxRevenue: number;
  otcRevenue: number;
  drugClassBreakdown?: DrugClassBreakdownDto;
  activePromotionsCount?: number;
  totalRedemptionsCount?: number;
}
