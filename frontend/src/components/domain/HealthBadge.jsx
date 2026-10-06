import Badge from "../ui/Badge";

const LABELS = {
  HEALTHY: "Healthy",
  LSD: "LSD Flagged",
  FMD: "FMD Flagged",
  INCONCLUSIVE: "Needs Review",
  // The trained model was built and validated on cattle images only —
  // see backend disease_detection/model_data/torch_v1/training_report.json.
  // A listing for any other species gets this instead of a guessed badge.
  NOT_SCREENED: "Not Screened",
};

export default function HealthBadge({ status }) {
  if (!status || status === "PENDING") return null;
  const variant =
    status === "HEALTHY" ? "positive" :
    status === "INCONCLUSIVE" || status === "NOT_SCREENED" ? "neutral" :
    "negative";
  return <Badge variant={variant}>{LABELS[status] ?? status}</Badge>;
}
