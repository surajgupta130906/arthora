import { useState } from "react";
import type { Timing } from "./delayBudget";

export function useBudgetInputs() {
  const [choice, choose] = useState<Timing>();
  const [cost, setCost] = useState("");
  const [reserve, setReserve] = useState("");
  const [date, setDate] = useState("");
  const [months, setMonths] = useState(1);
  return { choice, choose, cost, setCost, reserve, setReserve, date, setDate, months, setMonths };
}
