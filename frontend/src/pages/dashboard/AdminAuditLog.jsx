import { useEffect, useState } from "react";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import { ADMIN_NAV } from "../../components/layout/adminNav";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import { usePageTitle } from "../../hooks/usePageTitle";

const ACTION_FILTERS = [
  ["", "All"],
  ["user.", "Users"],
  ["verification.", "Verification"],
  ["listing.", "Listings"],
  ["report.", "Reports"],
  ["fraud_alert.", "Fraud"],
  ["payment.", "Refunds"],
  ["payout.", "Payouts"],
];

/** Read-only record of every admin action: who did what, to whom, when. */
export default function AdminAuditLog() {
  usePageTitle("Admin · Audit log");
  const [filter, setFilter] = useState("");
  const [entries, setEntries] = useState([]);
  const [next, setNext] = useState(null);
  const [status, setStatus] = useState("loading");

  const load = () => {
    setStatus("loading");
    client
      .get("/audit/", { params: filter ? { action: filter } : {} })
      .then(({ data }) => {
        setEntries(data.results ?? data);
        setNext(data.next ?? null);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, [filter]);

  const loadMore = async () => {
    const { data } = await client.get(next);
    setEntries((prev) => [...prev, ...data.results]);
    setNext(data.next);
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Admin Dashboard" items={ADMIN_NAV}>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h3 className="font-display text-xl text-ink">Audit Log</h3>
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="border border-line bg-paper px-3 py-1.5 text-sm"
          >
            {ACTION_FILTERS.map(([value, label]) => (
              <option key={label} value={value}>{label}</option>
            ))}
          </select>
        </div>

        {status === "error" && <ErrorState onRetry={load} />}
        {status === "ready" && entries.length === 0 && <EmptyState title="No admin actions recorded yet." description="" />}

        {status === "ready" && entries.length > 0 && (
          <div className="border-t border-line">
            {entries.map((e) => (
              <div key={e.id} className="grid grid-cols-[9rem_1fr] gap-3 border-b border-line py-2 text-sm">
                <span className="font-mono text-xs text-ink/50">{new Date(e.created_at).toLocaleString()}</span>
                <span>
                  <span className="font-medium">{e.actor_username ?? "system"}</span>{" "}
                  <span className="font-mono text-xs text-gold-dark">{e.action}</span> {e.target_label}
                  {Object.entries(e.details || {})
                    .filter(([, v]) => v)
                    .map(([k, v]) => (
                      <span key={k} className="text-xs text-ink/50"> · {k}: {String(v)}</span>
                    ))}
                </span>
              </div>
            ))}
            {next && (
              <div className="text-center mt-4">
                <Button size="compact" variant="secondary" onClick={loadMore}>
                  Load more
                </Button>
              </div>
            )}
          </div>
        )}
      </DashboardShell>
    </div>
  );
}
