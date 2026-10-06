import { useEffect, useState } from "react";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import Button from "../../components/ui/Button";
import FormField from "../../components/ui/FormField";
import Alert from "../../components/ui/Alert";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import Badge from "../../components/ui/Badge";
import { parseApiError } from "../../utils/parseApiError";
import { usePageTitle } from "../../hooks/usePageTitle";

const NAV_ITEMS = [
  { to: "/dashboard/vet", label: "Consultation Queue" },
  { to: "/dashboard/vet/availability", label: "Availability" },
];

export default function VetAvailability() {
  usePageTitle("Your availability");
  const [slots, setSlots] = useState([]);
  const [status, setStatus] = useState("loading");
  const [form, setForm] = useState({ date: "", start_time: "", end_time: "" });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = () => {
    setStatus("loading");
    client
      .get("/vet/my-slots/")
      .then(({ data }) => {
        setSlots(data.results ?? data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, []);

  const handleAdd = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await client.post("/vet/my-slots/", form);
      setForm({ date: "", start_time: "", end_time: "" });
      load();
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await client.delete(`/vet/my-slots/${id}/`);
      load();
    } catch {
      /* booked slots are protected server-side; card just won't disappear */
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Vet Dashboard" items={NAV_ITEMS}>
        <h1 className="font-display text-2xl text-ink mb-6">Manage Availability</h1>

        <form onSubmit={handleAdd} className="grid sm:grid-cols-4 gap-3 mb-8 items-end">
          <FormField label="Date" type="date" required value={form.date} onChange={(e) => setForm((f) => ({ ...f, date: e.target.value }))} />
          <FormField label="Start Time" type="time" required value={form.start_time} onChange={(e) => setForm((f) => ({ ...f, start_time: e.target.value }))} />
          <FormField label="End Time" type="time" required value={form.end_time} onChange={(e) => setForm((f) => ({ ...f, end_time: e.target.value }))} />
          <Button type="submit" isLoading={submitting}>
            Add Slot
          </Button>
        </form>

        {error && <Alert variant="error" className="mb-6">{error}</Alert>}

        {status === "loading" && <p className="text-ink/40 text-sm">Loading…</p>}
        {status === "error" && <ErrorState onRetry={load} />}

        {status === "ready" && slots.length === 0 && (
          <EmptyState title="No slots published yet" description="Add a slot above so patients can book you." />
        )}

        {status === "ready" && slots.length > 0 && (
          <div className="divide-y divide-line border-t border-b border-line">
            {slots.map((slot) => (
              <div key={slot.id} className="flex items-center justify-between py-3">
                <div className="flex items-center gap-3">
                  <span className="font-mono text-sm text-ink">
                    {slot.date} · {slot.start_time.slice(0, 5)}–{slot.end_time.slice(0, 5)}
                  </span>
                  <Badge variant={slot.is_booked ? "positive" : "neutral"}>
                    {slot.is_booked ? "Booked" : "Open"}
                  </Badge>
                </div>
                {!slot.is_booked && (
                  <Button size="compact" variant="destructive" onClick={() => handleDelete(slot.id)}>
                    Remove
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
      </DashboardShell>
    </div>
  );
}
