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
import { parseApiError } from "../../utils/parseApiError";
import { usePageTitle } from "../../hooks/usePageTitle";

const FILTERS = [
  ["OPEN", "Open"],
  ["ACTIONED", "Actioned"],
  ["DISMISSED", "Dismissed"],
];

/** Moderation queue for user reports on listings and people. */
export default function AdminReports() {
  usePageTitle("Admin · Reports");
  const [filter, setFilter] = useState("OPEN");
  const [reports, setReports] = useState([]);
  const [status, setStatus] = useState("loading");
  const [notes, setNotes] = useState({});
  const [error, setError] = useState("");

  const load = () => {
    setStatus("loading");
    client
      .get("/safety/admin/reports/", { params: { status: filter } })
      .then(({ data }) => {
        setReports(data.results ?? data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, [filter]);

  const resolve = async (id, outcome) => {
    setError("");
    try {
      await client.post(`/safety/admin/reports/${id}/resolve/`, { status: outcome, note: notes[id] || "" });
      setReports((prev) => prev.filter((r) => r.id !== id));
    } catch (err) {
      setError(parseApiError(err, "Couldn't update that report."));
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Admin Dashboard" items={ADMIN_NAV}>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h3 className="font-display text-xl text-ink">Reports</h3>
          <div className="flex gap-1">
            {FILTERS.map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => setFilter(value)}
                className={`px-3 py-1 text-xs border ${filter === value ? "bg-ink text-paper border-ink" : "border-line text-ink/60"}`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        {error && <p className="text-sm text-clay mb-3">{error}</p>}
        {status === "error" && <ErrorState onRetry={load} />}
        {status === "ready" && reports.length === 0 && (
          <EmptyState title="Nothing here." description="Reports from users about listings and people show up here." />
        )}

        {status === "ready" && reports.length > 0 && (
          <div className="border-t border-line">
            {reports.map((r) => (
              <div key={r.id} className="border-b border-line py-4 space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="negative">{r.reason_display}</Badge>
                  {r.open_reports_on_target > 1 && (
                    <Badge variant="negative">{r.open_reports_on_target} open reports</Badge>
                  )}
                  <span className="text-xs text-ink/40 font-mono">{new Date(r.created_at).toLocaleString()}</span>
                </div>
                <p className="text-sm text-ink">
                  {r.listing ? (
                    <>
                      Listing: <Link to={`/listings/${r.listing}`} className="underline">{r.listing_title}</Link>
                      {" · "}
                      <Link to={`/dashboard/admin/users/${r.listing_seller}`} className="underline">seller</Link>
                    </>
                  ) : (
                    <>
                      User: <Link to={`/dashboard/admin/users/${r.reported_user}`} className="underline">{r.reported_user_name}</Link>
                    </>
                  )}
                </p>
                {r.details && <p className="text-sm text-ink/70">"{r.details}"</p>}
                <p className="text-xs text-ink/50">
                  Reported by {r.reporter_name} ({r.reporter_username})
                </p>
                {r.status === "OPEN" ? (
                  <div className="flex flex-wrap gap-2 items-center">
                    <input
                      type="text"
                      placeholder="Note (what you did)"
                      value={notes[r.id] || ""}
                      onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })}
                      className="flex-1 min-w-[12rem] border border-line bg-paper px-3 py-1.5 text-sm"
                    />
                    <Button size="compact" onClick={() => resolve(r.id, "ACTIONED")}>
                      Action taken
                    </Button>
                    <Button size="compact" variant="secondary" onClick={() => resolve(r.id, "DISMISSED")}>
                      Dismiss
                    </Button>
                  </div>
                ) : (
                  r.resolution_note && <p className="text-xs text-ink/50">Note: {r.resolution_note}</p>
                )}
              </div>
            ))}
          </div>
        )}
        <p className="text-xs text-ink/40 mt-4">
          Act with the existing tools first — suspend or ban from the user's page, reject the listing from Overview —
          then record the outcome here.
        </p>
      </DashboardShell>
    </div>
  );
}
