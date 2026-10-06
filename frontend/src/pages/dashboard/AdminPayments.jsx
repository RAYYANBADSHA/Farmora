import { useEffect, useState } from "react";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import { ADMIN_NAV } from "../../components/layout/adminNav";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import ErrorState from "../../components/ui/ErrorState";
import { formatCurrency } from "../../utils/formatCurrency";
import { parseApiError } from "../../utils/parseApiError";
import { usePageTitle } from "../../hooks/usePageTitle";

function Stat({ label, value, hint }) {
  return (
    <div>
      <p className="font-mono text-[10px] uppercase tracking-widest text-ink/50">{label}</p>
      <p className="font-mono text-2xl text-ink">{value}</p>
      {hint && <p className="text-xs text-ink/40">{hint}</p>}
    </div>
  );
}

/** Revenue, refunds owed to patients, and payouts owed to vets. */
export default function AdminPayments() {
  usePageTitle("Admin · Payments");
  const [revenue, setRevenue] = useState(null);
  const [refunds, setRefunds] = useState([]);
  const [balances, setBalances] = useState([]);
  const [recent, setRecent] = useState([]);
  const [status, setStatus] = useState("loading");
  const [inputs, setInputs] = useState({});
  const [error, setError] = useState("");

  const load = () => {
    setStatus("loading");
    Promise.all([
      client.get("/payments/admin/revenue/"),
      client.get("/payments/admin/payments/", { params: { status: "REFUND_PENDING" } }),
      client.get("/payments/admin/payouts/balances/"),
      client.get("/payments/admin/payments/"),
    ])
      .then(([rev, ref, bal, all]) => {
        setRevenue(rev.data);
        setRefunds(ref.data.results ?? ref.data);
        setBalances(bal.data);
        setRecent((all.data.results ?? all.data).slice(0, 15));
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, []);

  const setInput = (key, value) => setInputs((prev) => ({ ...prev, [key]: value }));

  const markRefunded = async (payment) => {
    setError("");
    try {
      await client.post(`/payments/admin/payments/${payment.id}/refunded/`, { reference: inputs[`ref-${payment.id}`] || "" });
      load();
    } catch (err) {
      setError(parseApiError(err, "Couldn't mark that refund."));
    }
  };

  const recordPayout = async (row) => {
    setError("");
    try {
      await client.post("/payments/admin/payouts/", {
        vet: row.vet,
        amount: inputs[`amt-${row.vet}`] || row.owed,
        reference: inputs[`pref-${row.vet}`] || "",
      });
      load();
    } catch (err) {
      setError(parseApiError(err, "Couldn't record that payout."));
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Admin Dashboard" items={ADMIN_NAV}>
        <h3 className="font-display text-xl text-ink mb-4">Payments & Payouts</h3>
        {status === "error" && <ErrorState onRetry={load} />}
        {error && <p className="text-sm text-clay mb-3">{error}</p>}

        {status === "ready" && revenue && (
          <div className="space-y-10">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-6 pb-6 border-b border-line">
              <Stat label="Platform revenue" value={formatCurrency(revenue.platform_revenue)} />
              <Stat label="Featured listings" value={formatCurrency(revenue.featured_revenue)} hint={`${revenue.featured_count} sold`} />
              <Stat
                label="Consultation commission"
                value={formatCurrency(revenue.consultation_commission)}
                hint={`${revenue.consultation_count} paid · ${formatCurrency(revenue.consultation_gross)} gross`}
              />
              <Stat
                label="Owed out"
                value={formatCurrency(Number(revenue.pending_refunds_amount) + Number(revenue.vet_balances_owed))}
                hint={`${revenue.pending_refunds_count} refunds · vets ${formatCurrency(revenue.vet_balances_owed)}`}
              />
            </div>

            {revenue.monthly.length > 0 && (
              <section>
                <h4 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-2">Last 6 months</h4>
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-start text-xs text-ink/50 border-b border-line">
                      <th className="py-2 font-normal">Month</th>
                      <th className="py-2 font-normal text-end">Featured</th>
                      <th className="py-2 font-normal text-end">Commission</th>
                      <th className="py-2 font-normal text-end">Payments</th>
                    </tr>
                  </thead>
                  <tbody>
                    {revenue.monthly.map((m) => (
                      <tr key={m.month} className="border-b border-line font-mono">
                        <td className="py-2">{m.month}</td>
                        <td className="py-2 text-end">{formatCurrency(m.featured)}</td>
                        <td className="py-2 text-end">{formatCurrency(m.commission)}</td>
                        <td className="py-2 text-end">{m.payments}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}

            <section>
              <h4 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-2">
                Refunds to send ({refunds.length})
              </h4>
              {refunds.length === 0 ? (
                <p className="text-sm text-ink/40">None pending.</p>
              ) : (
                refunds.map((p) => (
                  <div key={p.id} className="flex flex-wrap items-center gap-2 border-b border-line py-3 text-sm">
                    <span className="flex-1 min-w-[14rem]">
                      {formatCurrency(p.amount)} to {p.payer_name} ({p.payer_email}) · ref {p.reference} · {p.refund_reason}
                    </span>
                    <input
                      type="text"
                      placeholder="Gateway refund ID"
                      value={inputs[`ref-${p.id}`] || ""}
                      onChange={(e) => setInput(`ref-${p.id}`, e.target.value)}
                      className="border border-line bg-paper px-2 py-1 text-sm"
                    />
                    <Button size="compact" onClick={() => markRefunded(p)}>
                      Mark refunded
                    </Button>
                  </div>
                ))
              )}
              <p className="text-xs text-ink/40 mt-2">Send the refund from the JazzCash merchant portal first, then record its ID here.</p>
            </section>

            <section>
              <h4 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-2">Vet balances</h4>
              {balances.length === 0 ? (
                <p className="text-sm text-ink/40">No vet earnings yet.</p>
              ) : (
                balances.map((row) => (
                  <div key={row.vet} className="flex flex-wrap items-center gap-2 border-b border-line py-3 text-sm">
                    <span className="flex-1 min-w-[14rem]">
                      Dr. {row.vet_name} · earned {formatCurrency(row.earned)} · paid {formatCurrency(row.paid_out)} ·{" "}
                      <strong>owed {formatCurrency(row.owed)}</strong>
                    </span>
                    {Number(row.owed) > 0 && (
                      <>
                        <input
                          type="number"
                          placeholder={row.owed}
                          value={inputs[`amt-${row.vet}`] || ""}
                          onChange={(e) => setInput(`amt-${row.vet}`, e.target.value)}
                          className="w-28 border border-line bg-paper px-2 py-1 text-sm"
                        />
                        <input
                          type="text"
                          placeholder="Transfer ID"
                          value={inputs[`pref-${row.vet}`] || ""}
                          onChange={(e) => setInput(`pref-${row.vet}`, e.target.value)}
                          className="border border-line bg-paper px-2 py-1 text-sm"
                        />
                        <Button size="compact" onClick={() => recordPayout(row)}>
                          Record payout
                        </Button>
                      </>
                    )}
                  </div>
                ))
              )}
            </section>

            <section>
              <h4 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-2">Recent payments</h4>
              {recent.map((p) => (
                <div key={p.id} className="flex flex-wrap justify-between gap-2 border-b border-line py-2 text-sm">
                  <span>
                    {p.purpose_display} · {p.payer_name}
                    {p.listing_title && ` · ${p.listing_title}`}
                  </span>
                  <span className="font-mono">
                    {formatCurrency(p.amount)}{" "}
                    <Badge variant={p.status === "SUCCEEDED" ? "positive" : p.status === "FAILED" ? "negative" : "neutral"}>
                      {p.status_display}
                    </Badge>
                  </span>
                </div>
              ))}
            </section>
          </div>
        )}
      </DashboardShell>
    </div>
  );
}
