import Badge from "../ui/Badge";

const CONFIG = {
  PENDING: { label: "Pending Confirmation", variant: "neutral" },
  CONFIRMED: { label: "Confirmed", variant: "positive" },
  COMPLETED: { label: "Completed", variant: "positive" },
  CANCELLED: { label: "Cancelled", variant: "negative" },
  NO_SHOW: { label: "No Show", variant: "negative" },
};

export default function AppointmentStatusBadge({ status }) {
  const config = CONFIG[status] ?? { label: status, variant: "neutral" };
  return <Badge variant={config.variant}>{config.label}</Badge>;
}
