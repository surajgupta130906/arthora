import axios from "axios";

export interface WorkspaceIdentity {
  id: number;
  email: string;
  full_name: string;
  workspaces: { id: number; name: string; role: string }[];
}

export type RecordKind = "accounts" | "transactions" | "expected-payments" | "budgets";
export type FinancialRecord = Record<string, string | number | boolean | null>;

export function workspaceClient(token: string) {
  return axios.create({
    baseURL: "/api/v1",
    timeout: 30000,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
}
