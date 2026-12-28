import axios from "axios";

import type {
  Dashboard,
  Transaction,
  ExpectedPayment,
  BudgetItem,
  Forecast,
  DelayScenario,
  PaymentDelay,
  MultipleDelayScenario,
} from "../types/finance";

const api = axios.create({
  baseURL: "/api/v1/demo",
  timeout: 30000,
});

export const financeApi = {
  intelligence: async () => (await api.get<import("../types/finance").Intelligence>("/intelligence")).data,

  dashboard: async () =>
    (await api.get<Dashboard>("/dashboard")).data,

  transactions: async () =>
    (await api.get<Transaction[]>("/transactions")).data,

  payments: async () =>
    (await api.get<ExpectedPayment[]>("/expected-payments")).data,

  budgets: async () =>
    (await api.get<BudgetItem[]>("/budgets")).data,

  forecast: async () =>
    (await api.get<Forecast>("/forecast")).data,

  simulateDelay: async (
    paymentId: number,
    delayDays: number
  ) =>
    (
      await api.post<DelayScenario>("/simulate-delay", {
        payment_id: paymentId,
        delay_days: delayDays,
      })
    ).data,

  simulateDelays: async (
    delays: PaymentDelay[], max_extension_days = 7, locked_bill_ids: number[] = []
  ) =>
    (
      await api.post<MultipleDelayScenario>(
        "/simulate-delays",
        { delays, max_extension_days, locked_bill_ids }
      )
    ).data,
};
