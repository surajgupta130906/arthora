export type Money = number | string;

export interface Dashboard {
  demo_mode: boolean;
  organization: string;
  available_cash: Money;
  total_inflow: Money;
  total_outflow: Money;
  net_cash_flow: Money;
  expected_inflow: Money;
  planned_expenses: Money;
  projected_balance: Money;
  expense_categories: {
    name: string;
    amount: Money;
  }[];
  accounts: {
    id: number;
    name: string;
    type: string;
    balance: Money;
  }[];
  transaction_count: number;
  period_start: string;
  period_end: string;
}

export interface Transaction {
  id: number;
  account_id: number;
  transaction_type: "inflow" | "outflow";
  category: string;
  amount: Money;
  description: string | null;
  transaction_date: string;
}

export interface ExpectedPayment {
  id: number;
  source_name: string;
  source_type: string;
  amount: Money;
  due_date: string;
  expected_date: string;
  status: string;
}

export interface BudgetItem {
  id: number;
  name: string;
  category: string;
  planned_amount: Money;
  due_date: string;
  priority: string;
  is_recurring: boolean;
  status: string;
}

export interface ForecastEvent {
  priority?: string | null;
  event_id: number;
  name: string;
  date: string;
  type: "inflow" | "outflow";
  amount: Money;
  previous_balance: Money;
  projected_balance: Money;
  funding_gap: Money;
}

export interface AffectedObligation {
  event_id: number;
  name: string;
  date: string;
  amount: Money;
  priority: string;
  unfunded_amount: Money;
}

export interface Forecast {
  as_of?: string;
  opening_balance: Money;
  closing_balance: Money;
  total_inflow: Money;
  total_outflow: Money;
  minimum_balance: Money;
  maximum_funding_gap: Money;
  first_shortage_date: string | null;
  affected_obligations: AffectedObligation[];
  timeline: ForecastEvent[];
}

export interface DelayScenario {
  payment_id: number;
  delay_days: number;
  baseline: Forecast;
  scenario: Forecast;
  additional_funding_gap: Money;
  newly_affected_obligations: AffectedObligation[];
}

export interface PaymentDelay {
  payment_id: number;
  delay_days: number;
}

export interface DelayedPayment {
  payment_id: number;
  name: string;
  amount: Money;
  original_date: string;
  revised_date: string;
  delay_days: number;
}

export interface MultipleDelayScenario {
  planning?: PaymentPlan;
  delayed_payments: DelayedPayment[];
  total_delayed_amount: Money;
  baseline: Forecast;
  scenario: Forecast;
  additional_funding_gap: Money;
  minimum_balance_reduction: Money;
  newly_affected_obligations: AffectedObligation[];
  has_shortage: boolean;
}

export interface CashRisk {
  shortfall_probability: number;
  funding_gap_p50: number;
  funding_gap_p90: number;
  closing_balance_p10: number;
  closing_balance_p50: number;
  closing_balance_p90: number;
}

export interface PaymentImpact {
  scheduled: string; arrival: string; delay_days: number;
  baseline_gap: number; peak_gap: number; extra_gap: number; lowest_balance: number;
  affected: { id: number; name: string; priority: string; extra_short: number; date: string }[];
  requests: { amount: number; date: string }[];
  request_total: number; remainder: number;
}

export type JointCase = "pair" | "estimated" | "all15" | "severe";
export interface CollectionPlan {
  actions: { id: number; name: string; date: string; amount: Money }[];
  total: Money; remaining_gap: Money; closing_balance: Money;
}
export interface JointRisk {
  baseline_gap: Money; count: number;
  linked: { overlap_probability: number; shortfall_probability: number; mean_gap: number } | null;
  cases: Partial<Record<JointCase, {
    moves: DelayedPayment[]; peak_gap: Money; extra_gap: Money; first_need: string | null;
    affected: { name: string; id: number; date: string; priority: string; extra_short: Money; gap: Money }[];
    plans: CollectionPlan[];
  }>>;
}

export interface Intelligence {
  joint?: JointRisk | null;
  impacts?: Record<number, PaymentImpact>;
  quality?: {
    history_count: number; pending: number; scored: number;
    excluded: { missing_dates: number; future: number; invalid: number };
  };
  registry?: { id: number | null; version: string; trained_on: string | null; reused: boolean };
  monitoring?: null | {
    overdue?: number; including_overdue_brier?: number | null; including_overdue_baseline?: number | null;
    evaluated: number; waiting: number; excluded: number; brier: number | null;
    baseline_brier: number | null; late_days_mae: number | null; review: boolean;
  };
  data_source: string;
  evaluation: {
    train_count: number;
    test_count: number;
    brier: number;
    baseline_brier: number;
    late_days_mae: number | null;
    cutoff: string;
    selected_model: string;
    model_weight?: number;
    windows?: {start: string; end_exclusive: string; known: number; count: number;
      selected_brier: number; baseline_brier: number}[];
    selection?: {windows: number; comparisons: Record<string, {wins: number}>};
    reliability?: {from: number; count: number; predicted: number; observed: number}[];
    validation_count: number; calibration_count: number; excluded_count: number;
    selected_brier: number; calibrated: boolean; limited_validation: boolean;
    days_method: string; baseline_mae: number | null; late_count: number;
  };
  payments: {
    payment_id: number;
    late_probability: number;
    estimated_days_if_late: number;
    history_count: number;
    model_version: string;
    prior_late_rate: number;
  }[];
  liquidity: CashRisk & {
    mean_gap: number; overlap_probability: number;
    horizons: Record<string, CashRisk>;
    timeline: { date: string; scheduled: number; p10: number; p50: number; p90: number }[];
    simulations: number;
    assumption: string;
  };
}

export interface BudgetAmounts {
  budget: Money;
  spent: Money;
  outstanding: Money;
  variance: Money;
}

export interface MonthlyBudget extends BudgetAmounts {
  month: string;
  as_of: string;
  categories: (BudgetAmounts & { category: string })[];
}

export interface PaymentPlan {
  snapshot: string;
  request: { delays: PaymentDelay[]; locked_bill_ids: number[]; max_extension_days: number };
  combined: null | {
    actions: {kind: string; event_id: number; name: string; amount: Money; from_date: string; to_date: string}[];
    remaining_gap: Money; gap_reduction: Money; first_shortage_date: string | null;
    closing_balance: Money; affected: AffectedObligation[];
  };
  extension_days: number;
  truncated: boolean;
  options: {
    kind: "collect" | "optional" | "negotiate";
    name: string;
    amount: Money;
    event_id: number;
    instalments: { date: string; amount: Money }[];
    from_date: string;
    to_date: string;
    remaining_gap: Money;
    gap_reduction: Money;
    first_shortage_date: string | null;
    affected: AffectedObligation[];
    closing_balance: Money;
  }[];
}
