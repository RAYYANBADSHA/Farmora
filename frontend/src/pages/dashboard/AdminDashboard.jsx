import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import { ADMIN_NAV } from "../../components/layout/adminNav";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import { StatCardSkeleton } from "../../components/ui/Skeleton";
import { formatCurrency } from "../../utils/formatCurrency";
import { usePageTitle } from "../../hooks/usePageTitle";


export default function AdminDashboard() {
  usePageTitle("Admin");
  const [data, setData] = useState(null);
  const [status, setStatus] = useState("loading");
  const [actioningId, setActioningId] = useState(null);

  const load = () => {
    setStatus("loading");
    client
      .get("/listings/admin/stats/")
      .then(({ data }) => {
        setData(data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, []);

  const moderate = async (id, action) => {
    let reason = "";
    if (action === "reject") {
      // The seller sees this, so the listing can be fixed and resubmitted.
      reason = window.prompt("Why is this listing being rejected? The seller will see this.") ?? "";
      if (!reason.trim()) return;
    }
    setActioningId(id);
    try {
      await client.post(`/listings/${id}/moderate/`, { action, reason });
      setData((prev) => ({
        ...prev,
        pending_listings: prev.pending_listings.filter((l) => l.id !== id),
        counts: {
          ...prev.counts,
          pending_review: prev.counts.pending_review - 1,
          [action === "approve" ? "active" : "rejected"]: prev.counts[action === "approve" ? "active" : "rejected"] + 1,
        },
      }));
    } catch {
      // Non-critical failure path: reload from the server so the UI can't
      // drift from real state if the optimistic update above was wrong.
      load();
    } finally {
      setActioningId(null);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Admin Dashboard" items={ADMIN_NAV}>
        {status === "error" && <ErrorState onRetry={load} />}

        {status !== "error" && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-6 mb-10">
              {status === "loading" ? (
                [1, 2, 3, 4, 5].map((i) => <StatCardSkeleton key={i} />)
              ) : (
                <>
                  <Stat label="Total" value={data.counts.total} trend={data.trend?.change_percent} />
                  <Stat label="Pending Review" value={data.counts.pending_review} highlight />
                  <Stat label="Active" value={data.counts.active} />
                  <Stat label="Sold" value={data.counts.sold} />
                  <Stat label="Rejected" value={data.counts.rejected} />
                </>
              )}
            </div>

            <h3 className="font-display text-xl text-ink mb-4">Needs Review</h3>

            {status === "ready" && data.pending_listings.length === 0 && (
              <EmptyState title="Nothing waiting for review." description="New listings will appear here as sellers publish them." />
            )}

            {status === "ready" && data.pending_listings.length > 0 && (
              <div className="border-t border-line">
                {data.pending_listings.map((l) => (
                  <div key={l.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-line py-3">
                    <Link to={`/listings/${l.id}`} className="hover:underline">
                      <p className="text-ink">{l.title}</p>
                      <p className="text-xs text-ink/40">
                        {l.seller_username} · {l.animal_type} · {formatCurrency(l.starting_price)}
                      </p>
                    </Link>
                    <div className="flex gap-2">
                      <Button
                        size="compact"
                        variant="secondary"
                        isLoading={actioningId === l.id}
                        onClick={() => moderate(l.id, "reject")}
                      >
                        Reject
                      </Button>
                      <Button
                        size="compact"
                        isLoading={actioningId === l.id}
                        onClick={() => moderate(l.id, "approve")}
                      >
                        Approve
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </DashboardShell>
    </div>
  );
}

function Stat({ label, value, highlight, trend }) {
  return (
    <div>
      <p className="font-mono text-xs uppercase tracking-widest text-ink/50">{label}</p>
      <p className={`font-mono text-2xl ${highlight && value > 0 ? "text-gold-dark" : "text-ink"}`}>{value}</p>
      {trend !== undefined && trend !== null && (
        <p className={`font-mono text-xs mt-0.5 ${trend > 0 ? "text-forest" : trend < 0 ? "text-clay" : "text-ink/40"}`}>
          {trend > 0 ? "▲" : trend < 0 ? "▼" : "–"} {Math.abs(trend)}% vs last week
        </p>
      )}
    </div>
  );
}
