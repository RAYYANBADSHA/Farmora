import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import client from "../api/client";
import Header from "../components/layout/Header";
import PageContainer from "../components/layout/PageContainer";
import Alert from "../components/ui/Alert";
import { formatCurrency } from "../utils/formatCurrency";
import { usePageTitle } from "../hooks/usePageTitle";

/**
 * Where the payment gateway sends the browser back to. The status in the
 * URL is only a hint for the first render — the page re-reads the payment
 * from the API, since that's the state the backend actually settled.
 */
export default function BillingResult() {
  usePageTitle("Payment result");
  const [searchParams] = useSearchParams();
  const reference = searchParams.get("ref");
  const [payment, setPayment] = useState(null);
  const [loadFailed, setLoadFailed] = useState(false);

  useEffect(() => {
    client
      .get("/payments/history/")
      .then(({ data }) => {
        const rows = data.results ?? data;
        const match = rows.find((p) => p.reference === reference);
        if (match) setPayment(match);
        else setLoadFailed(true);
      })
      .catch(() => setLoadFailed(true));
  }, [reference]);

  const succeeded = payment?.status === "SUCCEEDED";
  const continueLink = payment?.purpose === "FEATURED_LISTING" && payment.listing
    ? { to: `/listings/${payment.listing}`, label: "Back to your listing" }
    : { to: "/health/my-activity", label: "Back to your appointments" };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer>
        <div className="max-w-lg">
          <h1 className="font-display text-3xl text-ink">Payment</h1>

          {!payment && !loadFailed && <p className="mt-4 text-ink/50 font-mono text-sm">Checking payment…</p>}

          {loadFailed && (
            <Alert variant="error" className="mt-4">
              We couldn't find that payment. If money left your account, contact support with reference{" "}
              <span className="font-mono">{reference || "—"}</span>.
            </Alert>
          )}

          {payment && (
            <>
              <Alert variant={succeeded ? "success" : "error"} className="mt-4">
                {succeeded
                  ? `Payment of ${formatCurrency(payment.amount)} received — ${payment.purpose_display.toLowerCase()} is now active.`
                  : `Payment didn't go through${payment.failure_reason ? `: ${payment.failure_reason}` : "."} You haven't been charged.`}
              </Alert>
              <p className="mt-3 text-xs text-ink/50 font-mono">Reference: {payment.reference}</p>
              <div className="mt-6 flex gap-4 text-sm">
                <Link to={continueLink.to} className="text-ink underline">
                  {continueLink.label}
                </Link>
                <Link to="/billing" className="text-ink/60 hover:text-ink">
                  All payments
                </Link>
              </div>
            </>
          )}
        </div>
      </PageContainer>
    </div>
  );
}
