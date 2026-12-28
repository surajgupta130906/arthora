import type { BudgetAmounts, MonthlyBudget } from "../types/finance";

export function budgetLabel(row: BudgetAmounts) {
  if (!Number(row.budget) && Number(row.spent)) return "Unbudgeted";
  return Number(row.variance) < 0 ? "Over budget" : Number(row.variance) === 0 ? "On budget" : "Below budget";
}

export function budgetCsv(report: MonthlyBudget) {
  const lines = ["Month,Category,Budget INR,Spent INR,Unpaid INR,Budget minus spent INR,Status"];
  for (const row of report.categories) {
    // Keep arbitrary category names in one text cell when opened in a spreadsheet.
    const name = /^\s*[=+@-]/u.test(row.category) ? "'" + row.category : row.category;
    lines.push([report.month, '"' + name.replaceAll('"', '""') + '"', row.budget, row.spent,
      row.outstanding, row.variance, budgetLabel(row)].join(","));
  }
  lines.push([report.month, "Total", report.budget, report.spent, report.outstanding, report.variance, ""].join(","));
  return "\uFEFF" + lines.join("\r\n") + "\r\n";
}
