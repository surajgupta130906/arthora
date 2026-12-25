# Arthora interface structure

## Direction

Arthora is a cash-management workspace for small Indian businesses. Keep the
same navigation, visual language and financial terminology in the public demo
and the signed-in workspace. The demo uses fictional data. Business records
belong to the selected authenticated workspace.

## Entry points

- Home introduces Arthora and offers the demo and business sign-in.
- The demo opens the shared workspace shell with a visible Demo mode badge.
- Sign-in and registration lead to the same shell with the business name and
  profile. Back to home remains available from the sidebar.

## Page map

| Page | Purpose | Main content |
| --- | --- | --- |
| Overview | Understand cash position quickly | Four summary cards, cash forecast chart, spending donut, risk summary, cash timeline and shortcuts |
| Cash accounts | Manage sources of cash | Account list and add/edit form |
| Transactions | Record actual money movements | Category suggestions, account selection, date validation, list and CSV import in the business workspace |
| Customer payments | Track expected receipts | Customer, amount, due and expected dates, receipt status and record list |
| Budgets & bills | Plan spending | Planned obligations, dates, priorities and record list |
| Cash forecast | Review future cash | Summary cards, cash trend and timeline |
| Decision Lab | Explore payment delays | Scenario inputs, baseline comparison and affected bills |
| Insights | Review spending and payment risk | Spending breakdown and available risk analysis |
| Profile | Manage workspace access | Account details, workspace selection where available and sign-out |

The demo is read-only and offers examples. Business record editing is available
in the signed-in workspace. Keep labels and placement consistent when adding
demo examples or business features.

## Layout and visual rules

- Desktop uses a persistent sidebar, top bar and a padded content area.
  Small screens use a navigation drawer and stacked content.
- Start each page with a short context label and clear heading. Place the
  primary action close to the relevant list or form.
- Use summary cards for comparable headline figures. Place the cash trend
  beside the spending breakdown when space allows. Put the timeline and
  actionable risk information below.
- Use shared panels, input styles, buttons and focus indicators. Forms should
  label amounts in rupees, use local dates and explain empty states.
- Dark mode uses near-black backgrounds, charcoal panels and muted red accents
  (#80333E and #55232C). Light mode uses white panels, pale blue backgrounds and
  blue accents (#1D4ED8). Green indicates positive values and red indicates
  risk or negative values. Always pair color with text.
- Cash trends use the same chart component in both modes. Spending uses a
  donut with an INR total and category details. Compare scenarios with a
  labeled baseline and scenario series.
- Keep long names and values readable through wrapping and responsive grids.
  Preserve keyboard focus and respect reduced-motion preferences.

## Integration rules

Use AppShell and the shared navigation definitions for workspace pages.
Use MetricCard, CashFlowChart and ExpenseChart for consistent summaries.
Keep API data separate from presentation and avoid exposing fictional demo
records to authenticated workspaces. Add new destinations to the shared
navigation only when they have a useful page and a clear empty state.

Future settlement, recurring payments, budget variance, reports, accounting
connections and model monitoring should use these page areas where possible.
Their availability depends on the corresponding backend implementation.
