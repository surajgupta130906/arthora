import {
  ArrowDownLeft, BarChart3, CalendarDays, ChartNoAxesCombined, FlaskConical,
  FileSpreadsheet, LayoutDashboard, ReceiptText, Settings, Wallet,
} from "lucide-react";

export const workspaceNavigation = [
  { id: "Overview", label: "Overview", icon: LayoutDashboard },
  { id: "accounts", label: "Cash accounts", icon: Wallet },
  { id: "transactions", label: "Transactions", icon: ReceiptText },
  { id: "expected-payments", label: "Customer payments", icon: ArrowDownLeft },
  { id: "budgets", label: "Budgets & bills", icon: CalendarDays },
  { id: "Forecast", label: "Cash forecast", icon: ChartNoAxesCombined },
  { id: "Decision Lab", label: "Decision Lab", icon: FlaskConical },
  { id: "Insights", label: "Insights", icon: BarChart3 },
  { id: "Reports", label: "Reports & imports", icon: FileSpreadsheet },
  { id: "Profile", label: "Profile", icon: Settings },
] as const;

export type WorkspacePage = typeof workspaceNavigation[number]["id"];
