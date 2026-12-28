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

export function filterBudget(report: MonthlyBudget, term: string, status: string, sort: string): MonthlyBudget {
  const query = term.trim().toLocaleLowerCase("en-IN");
  const categories = report.categories.filter(row => row.category.toLocaleLowerCase("en-IN").includes(query)
    && (!status || (status === "Alerts" ? Number(row.variance) < 0 :
      status === "Unpaid" ? Number(row.outstanding) > 0 : budgetLabel(row) === status)));
  if (sort === "name") categories.sort((a,b) => a.category.localeCompare(b.category, "en-IN"));
  if (sort === "spent") categories.sort((a,b) => Number(b.spent) - Number(a.spent));
  if (sort === "unpaid") categories.sort((a,b) => Number(b.outstanding) - Number(a.outstanding));
  const sum = (key: keyof BudgetAmounts) => categories.reduce((n,row) => n + Math.round(Number(row[key])*10000), 0)/10000;
  return {...report, categories, budget:sum("budget"), spent:sum("spent"),
    variance:sum("variance"), outstanding:sum("outstanding")};
}
