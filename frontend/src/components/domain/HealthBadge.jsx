import Badge from "../ui/Badge";

const LABELS = {
  HEALTHY: "Healthy",
  LSD: "LSD Flagged",
  FMD: "FMD Flagged",
  INCONCLUSIVE: "Needs Review",
};

export default function HealthBadge({ status }) {
  if (!status || status === "PENDING") return null;
  const variant = status === "HEALTHY" ? "positive" : status === "INCONCLUSIVE" ? "neutral" : "negative";
  return <Badge variant={variant}>{LABELS[status] ?? status}</Badge>;
}
