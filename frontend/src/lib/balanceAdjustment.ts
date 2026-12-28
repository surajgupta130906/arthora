export type AdjustmentMode = "set" | "add" | "subtract";

// Keep the ledger's four decimal places, including on balances imported by CSV.
function units(value: string) {
  if (!/^-?(?:\d+(?:\.\d{0,4})?|\.\d{1,4})$/.test(value)) return null;
  const [whole, fraction = ""] = value.replace(/^-/, "").split(".");
  return BigInt(whole + fraction.padEnd(4, "0")) * (value.startsWith("-") ? -1n : 1n);
}

export function adjustmentPreview(current: string, mode: AdjustmentMode, value: string) {
  const before = units(current);
  const input = units(value);
  if (before == null || input == null || (mode !== "set" && input <= 0n)) return null;
  const change = mode === "set" ? input - before : mode === "add" ? input : -input;
  return { before, change, after: before + change };
}

export function formatBalance(amount: bigint) {
  const absolute = amount < 0n ? -amount : amount;
  const fraction = String(absolute % 10000n).padStart(4, "0").replace(/0{1,2}$/, "");
  return (amount < 0n ? "−₹" : "₹") + (absolute / 10000n).toLocaleString("en-IN") + "." + fraction;
}
