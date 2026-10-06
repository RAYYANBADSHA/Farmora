import Badge from "../ui/Badge";

const CONFIG = {
  DRAFT: { label: "Draft", variant: "neutral" },
  PENDING_REVIEW: { label: "Pending Review", variant: "neutral" },
  ACTIVE: { label: "Active", variant: "positive" },
  SOLD: { label: "Sold", variant: "positive" },
  CLOSED: { label: "Closed", variant: "neutral" },
  REJECTED: { label: "Rejected", variant: "negative" },
  EXPIRED: { label: "Expired", variant: "neutral" },
};

export default function StatusBadge({ status }) {
  const config = CONFIG[status] ?? { label: status, variant: "neutral" };
  return <Badge variant={config.variant}>{config.label}</Badge>;
}
