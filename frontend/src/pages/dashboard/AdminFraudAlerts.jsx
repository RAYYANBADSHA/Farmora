import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import { ADMIN_NAV } from "../../components/layout/adminNav";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import { formatCurrency } from "../../utils/formatCurrency";
import { usePageTitle } from "../../hooks/usePageTitle";

const FILTERS = [
  ["PENDING", "Pending"],
  ["CONFIRMED", "Confirmed"],
  ["DISMISSED", "Dismissed"],
];

/** Suspicious-bid queue from the fraud detector (ML score + IP-velocity rule). */
export default function AdminFraudAlerts() {
  usePageTitle("Admin · Fraud alerts");
  const [filter, setFilter] = useState("PENDING");
  const [alerts, setAlerts] = useState([]);
  const [stats, setStats] = useState(null);
  const [status, setStatus] = useState("loading");

  const load = () => {
    setStatus("loading");
    Promise.all([
      client.get("/fraud-detection/alerts/", { params: { status: filter } }),
      client.get("/fraud-detection/stats/"),
    ])
      .then(([alertsRes, statsRes]) => {
        setAlerts(alertsRes.data.results ?? alertsRes.data);
        setStats(statsRes.data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, [filter]);

  const review = async (id, outcome) => {
    await client.post(`/fraud-detection/alerts/${id}/review/`, { status: outcome }).catch(() => {});
    load();
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Admin Dashboard" items={ADMIN_NAV}>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h3 className="font-display text-xl text-ink">Fraud Alerts</h3>
          <div className="flex gap-1">
            {FILTERS.map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => setFilter(value)}
                className={`px-3 py-1 text-xs border ${filter === value ? "bg-ink text-paper border-ink" : "border-line text-ink/60"}`}
              >
                {label}
                {stats && ` (${stats[value.toLowerCase()]})`}
              </button>
            ))}
          </div>
        </div>
        <p className="text-xs text-ink/50 mb-4">
          Flagged bids are never blocked automatically. Confirm an alert after checking the bidder (and suspend them from
          their user page if needed), or dismiss it.
        </p>

        {status === "error" && <ErrorState onRetry={load} />}
        {status === "ready" && alerts.length === 0 && <EmptyState title="No alerts here." description="" />}

        {status === "ready" && alerts.length > 0 && (
          <div className="border-t border-line">
            {alerts.map((a) => (
              <div key={a.id} className="border-b border-line py-4 space-y-2">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Link to={`/dashboard/admin/users/${a.bidder_id}`} className="font-medium underline">
                    {a.bidder_username}
                  </Link>
                  <span className="text-ink/60">bid {formatCurrency(a.bid_amount)} on</span>
                  <Link to={`/listings/${a.listing_id}`} className="underline">{a.listing_title}</Link>
                  {a.is_stub_result && <Badge variant="neutral">Rule only</Badge>}
                  <span className="text-xs text-ink/40 font-mono">score {Number(a.anomaly_score).toFixed(2)}</span>
                </div>
                <ul className="text-xs text-ink/70 list-disc ps-5">
                  {(a.reasons || []).map((reason, i) => (
                    <li key={i}>{reason}</li>
                  ))}
                </ul>
                {a.status === "PENDING" && (
                  <div className="flex gap-2">
                    <Button size="compact" variant="destructive" onClick={() => review(a.id, "CONFIRMED")}>
                      Confirm fraud
                    </Button>
                    <Button size="compact" variant="secondary" onClick={() => review(a.id, "DISMISSED")}>
                      Dismiss
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </DashboardShell>
    </div>
  );
}
