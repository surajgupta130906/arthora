import { ArrowUpRight } from "lucide-react";

export default function MetricCard({ label, value, detail, positive = false }: {
  label: string; value: string; detail: string; positive?: boolean;
}) {
  return <article className="metric-card">
    <div className="metric-label">{label}<ArrowUpRight size={16}/></div>
    <h2>{value}</h2>
    <p className={positive ? "positive" : "muted"}>{detail}</p>
  </article>;
}
