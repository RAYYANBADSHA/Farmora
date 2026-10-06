import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import Header from "../components/layout/Header";
import PageContainer from "../components/layout/PageContainer";
import Badge from "../components/ui/Badge";
import EmptyState from "../components/ui/EmptyState";
import ErrorState from "../components/ui/ErrorState";
import { formatCurrency } from "../utils/formatCurrency";
import { usePageTitle } from "../hooks/usePageTitle";

const STATUS_VARIANT = { SUCCEEDED: "positive", FAILED: "negative", CANCELLED: "negative" };

/** Every payment the user has made — featured promotions and consultation fees. */
export default function Billing() {
  usePageTitle("Payments");
  const [payments, setPayments] = useState([]);
  const [status, setStatus] = useState("loading");

  const load = () => {
    setStatus("loading");
    client
      .get("/payments/history/")
      .then(({ data }) => {
        setPayments(data.results ?? data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, []);

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer>
        <h1 className="font-display text-3xl text-ink mb-6">Payments</h1>

        {status === "loading" && <p className="text-ink/50 font-mono text-sm">Loading…</p>}
        {status === "error" && <ErrorState onRetry={load} />}
        {status === "ready" && payments.length === 0 && (
          <EmptyState title="No payments yet." description="Featured promotions and vet consultation fees show up here." />
        )}

        {status === "ready" && payments.length > 0 && (
          <div className="border-t border-line">
            {payments.map((p) => (
              <div key={p.id} className="grid grid-cols-[1fr_auto] gap-4 border-b border-line py-4">
                <div>
                  <p className="text-ink">
                    {p.purpose_display}
                    {p.listing && (
                      <>
                        {" — "}
                        <Link to={`/listings/${p.listing}`} className="underline">
                          {p.listing_title}
                        </Link>
                      </>
                    )}
                  </p>
                  <p className="text-xs text-ink/50 font-mono mt-1">
                    {new Date(p.created_at).toLocaleString()} · {p.reference} · {p.provider}
                  </p>
                  {p.failure_reason && <p className="text-xs text-clay mt-1">{p.failure_reason}</p>}
                </div>
                <div className="text-end">
                  <p className="font-mono text-ink">{formatCurrency(p.amount)}</p>
                  <Badge variant={STATUS_VARIANT[p.status] ?? "neutral"} className="mt-1">
                    {p.status_display}
                  </Badge>
                </div>
              </div>
            ))}
          </div>
        )}
      </PageContainer>
    </div>
  );
}
