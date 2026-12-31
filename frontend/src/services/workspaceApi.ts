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
  const client=axios.create({
    baseURL: "/api/v1",
    timeout: 30000,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if(token) client.interceptors.response.use(response=>response,error=>{
    if(error.response?.status===401 && sessionStorage.getItem("arthora-session")===token){
      window.dispatchEvent(new Event("arthora-session-ended"));
    }
    return Promise.reject(error);
  });
  return client;
}
