import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import Header from "../../components/layout/Header";
import PageContainer from "../../components/layout/PageContainer";
import Panel from "../../components/ui/Panel";
import Button from "../../components/ui/Button";
import FormField from "../../components/ui/FormField";
import Alert from "../../components/ui/Alert";
import { parseApiError } from "../../utils/parseApiError";
import { usePageTitle } from "../../hooks/usePageTitle";

const ANIMAL_TYPES = ["COW", "GOAT", "SHEEP", "CAMEL", "BUFFALO", "OTHER"];
const PURPOSES = ["DAIRY", "MEAT", "BREEDING", "QURBANI"];
const HEALTH_STATUSES = [
  { value: "HEALTHY", label: "Healthy" },
  { value: "UNDERWEIGHT", label: "Underweight" },
  { value: "RECOVERING", label: "Recovering from illness" },
  { value: "UNKNOWN", label: "Not sure" },
];

const RESULT_ROWS = [
  { key: "dry_matter_intake_kg", label: "Total Dry Matter Intake", unit: "kg / day" },
  { key: "green_fodder_kg", label: "Green Fodder", unit: "kg / day" },
  { key: "dry_fodder_kg", label: "Dry Fodder / Roughage", unit: "kg / day" },
  { key: "concentrate_kg", label: "Concentrate Feed", unit: "kg / day" },
  { key: "water_liters", label: "Water Intake", unit: "liters / day" },
  { key: "expected_weight_gain_kg_per_month", label: "Expected Weight Gain", unit: "kg / month" },
];

export default function DietAdvisor() {
  usePageTitle("Diet advisor");
  const { user } = useAuth();
  const [form, setForm] = useState({
    animal_type: "COW",
    breed: "",
    age_months: "",
    weight_kg: "",
    purpose: "DAIRY",
    health_status: "HEALTHY",
  });
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [history, setHistory] = useState([]);

  useEffect(() => {
    if (!user) return;
    client.get("/nutrition/history/").then(({ data }) => setHistory(data.results ?? data)).catch(() => {});
  }, [user]);

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const { data } = await client.post("/nutrition/calculate/", form);
      setResult(data);
      if (data.id) setHistory((prev) => [data, ...prev]);
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer className="max-w-4xl">
        <div className="mb-8">
          <Link to="/health" className="text-sm text-ink/50 hover:text-ink">
            ← Health Center
          </Link>
          <h1 className="font-display text-3xl text-ink mt-2">Diet & Nutrition Advisor</h1>
          <p className="text-ink/60 mt-1">
            Enter your animal's details for an estimated daily feeding plan. This is a general guideline, not a
            substitute for a qualified veterinarian.
          </p>
        </div>

        <div className="grid md:grid-cols-2 gap-8">
          <Panel>
            <form onSubmit={handleSubmit} className="space-y-4">
              <FormField label="Animal Type" as="select" value={form.animal_type} onChange={update("animal_type")}>
                {ANIMAL_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t.charAt(0) + t.slice(1).toLowerCase()}
                  </option>
                ))}
              </FormField>

              <FormField label="Breed (optional)" value={form.breed} onChange={update("breed")} placeholder="e.g. Sahiwal" />

              <div className="grid grid-cols-2 gap-4">
                <FormField
                  label="Age (months)"
                  type="number"
                  min="0"
                  required
                  value={form.age_months}
                  onChange={update("age_months")}
                />
                <FormField
                  label="Weight (kg)"
                  type="number"
                  min="1"
                  step="0.1"
                  required
                  value={form.weight_kg}
                  onChange={update("weight_kg")}
                />
              </div>

              <FormField label="Purpose" as="select" value={form.purpose} onChange={update("purpose")}>
                {PURPOSES.map((p) => (
                  <option key={p} value={p}>
                    {p.charAt(0) + p.slice(1).toLowerCase()}
                  </option>
                ))}
              </FormField>

              <FormField label="Current Health" as="select" value={form.health_status} onChange={update("health_status")}>
                {HEALTH_STATUSES.map((h) => (
                  <option key={h.value} value={h.value}>
                    {h.label}
                  </option>
                ))}
              </FormField>

              {error && <Alert variant="error">{error}</Alert>}

              <Button type="submit" isLoading={submitting} className="w-full">
                Calculate Feeding Plan
              </Button>
            </form>
          </Panel>

          <div>
            {!result && (
              <Panel className="h-full flex items-center justify-center text-center">
                <p className="text-ink/40 text-sm">Fill in the form to see a feeding plan here.</p>
              </Panel>
            )}

            {result && (
              <Panel>
                <h2 className="font-display text-lg text-ink mb-1">Recommended Daily Feeding Plan</h2>
                <p className="text-xs text-ink/40 mb-5">
                  {result.animal_type_display} · {result.purpose_display}
                  {result.id ? " · Saved to your history" : ""}
                </p>

                <dl className="divide-y divide-line">
                  {RESULT_ROWS.map((row) => (
                    <div key={row.key} className="flex items-center justify-between py-3">
                      <dt className="text-sm text-ink/70">{row.label}</dt>
                      <dd className="font-mono text-sm text-ink">
                        {result[row.key]} <span className="text-ink/40">{row.unit}</span>
                      </dd>
                    </div>
                  ))}
                </dl>

                {result.notes && (
                  <Alert variant="info" className="mt-5">
                    {result.notes}
                  </Alert>
                )}
              </Panel>
            )}
          </div>
        </div>

        {history.length > 0 && (
          <div className="mt-12">
            <h3 className="font-display text-xl text-ink mb-4">Recent Plans</h3>
            <p className="text-xs text-ink/40 mb-2">Click any plan to see its full details above.</p>
            <div className="border-t border-line">
              {history.map((plan) => (
                <button
                  key={plan.id}
                  onClick={() => {
                    // Put the animal details this plan was made for back
                    // into the form, next to its result.
                    setForm({
                      animal_type: plan.animal_type,
                      breed: plan.breed ?? "",
                      age_months: String(plan.age_months ?? ""),
                      weight_kg: String(plan.weight_kg ?? ""),
                      purpose: plan.purpose,
                      health_status: plan.health_status ?? "HEALTHY",
                    });
                    setError("");
                    setResult(plan);
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                  className="w-full flex items-center justify-between gap-4 border-b border-line py-3 text-start hover:bg-paper-raised transition"
                >
                  <span className="text-sm text-ink">
                    {plan.animal_type_display} · {plan.purpose_display}
                  </span>
                  <span className="text-xs text-ink/40 font-mono">{new Date(plan.created_at).toLocaleDateString()}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </PageContainer>
    </div>
  );
}
