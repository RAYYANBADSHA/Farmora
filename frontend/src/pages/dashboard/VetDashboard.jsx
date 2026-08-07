import { useEffect, useState } from "react";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import Button from "../../components/ui/Button";
import FormField from "../../components/ui/FormField";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import Alert from "../../components/ui/Alert";
import Panel from "../../components/ui/Panel";
import { StatCardSkeleton } from "../../components/ui/Skeleton";
import AppointmentStatusBadge from "../../components/domain/AppointmentStatusBadge";
import { formatCurrency } from "../../utils/formatCurrency";
import { parseApiError } from "../../utils/parseApiError";

const NAV_ITEMS = [
  { to: "/dashboard/vet", label: "Consultation Queue" },
  { to: "/dashboard/vet/availability", label: "Availability" },
];

function PrescriptionForm({ appointmentId, onDone }) {
  const [form, setForm] = useState({ diagnosis: "", treatment: "", recommendations: "" });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await client.post(`/vet/appointments/${appointmentId}/prescription/`, form);
      onDone();
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3 mt-4 border-t border-line pt-4">
      <FormField
        label="Diagnosis"
        as="textarea"
        rows={2}
        required
        value={form.diagnosis}
        onChange={(e) => setForm((f) => ({ ...f, diagnosis: e.target.value }))}
      />
      <FormField
        label="Treatment"
        as="textarea"
        rows={2}
        required
        value={form.treatment}
        onChange={(e) => setForm((f) => ({ ...f, treatment: e.target.value }))}
      />
      <FormField
        label="Recommendations (optional)"
        as="textarea"
        rows={2}
        value={form.recommendations}
        onChange={(e) => setForm((f) => ({ ...f, recommendations: e.target.value }))}
      />
      {error && <Alert variant="error">{error}</Alert>}
      <Button size="compact" type="submit" isLoading={submitting}>
        Issue Prescription (PDF)
      </Button>
    </form>
  );
}

function ConsultationCard({ appointment, onAction, refresh }) {
  const [showPrescriptionForm, setShowPrescriptionForm] = useState(false);

  return (
    <Panel>
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="font-display text-lg text-ink">{appointment.patient_name}</h3>
            <AppointmentStatusBadge status={appointment.status} />
          </div>
          <p className="text-sm text-ink/60 mt-1">{appointment.reason}</p>
          {appointment.animal_type_display && (
            <p className="text-xs text-ink/40 mt-1">Animal: {appointment.animal_type_display}</p>
          )}
          <p className="text-xs text-ink/40 mt-1 font-mono">
            {appointment.slot_detail?.date} at {appointment.slot_detail?.start_time?.slice(0, 5)} ·{" "}
            {formatCurrency(appointment.consultation_fee)} ({appointment.payment_status.toLowerCase()})
          </p>
        </div>
        <div className="flex flex-col gap-2 shrink-0">
          {appointment.status === "PENDING" && (
            <>
              <Button size="compact" onClick={() => onAction(appointment.id, "confirm")}>
                Confirm
              </Button>
              <Button size="compact" variant="destructive" onClick={() => onAction(appointment.id, "cancel")}>
                Decline
              </Button>
            </>
          )}
          {appointment.status === "CONFIRMED" && (
            <>
              <Button size="compact" onClick={() => onAction(appointment.id, "complete")}>
                Mark Complete
              </Button>
              <Button size="compact" variant="destructive" onClick={() => onAction(appointment.id, "cancel")}>
                Cancel
              </Button>
            </>
          )}
          {appointment.status === "COMPLETED" && !appointment.prescription && (
            <Button size="compact" variant="secondary" onClick={() => setShowPrescriptionForm((s) => !s)}>
              {showPrescriptionForm ? "Close" : "Write Prescription"}
            </Button>
          )}
          {appointment.prescription && (
            <a href={appointment.prescription.pdf_file} target="_blank" rel="noreferrer">
              <Button size="compact" variant="secondary">
                View Prescription
              </Button>
            </a>
          )}
        </div>
      </div>
      {showPrescriptionForm && (
        <PrescriptionForm
          appointmentId={appointment.id}
          onDone={() => {
            setShowPrescriptionForm(false);
            refresh();
          }}
        />
      )}
    </Panel>
  );
}

export default function VetDashboard() {
  const [appointments, setAppointments] = useState([]);
  const [status, setStatus] = useState("loading");

  const load = () => {
    setStatus("loading");
    client
      .get("/vet/appointments/queue/")
      .then(({ data }) => {
        setAppointments(data.results ?? data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, []);

  const handleAction = async (id, action) => {
    try {
      await client.post(`/vet/appointments/${id}/action/`, { action });
      load();
    } catch {
      /* leave the card as-is; the vet can retry */
    }
  };

  const pending = appointments.filter((a) => a.status === "PENDING");
  const upcoming = appointments.filter((a) => a.status === "CONFIRMED");
  const past = appointments.filter((a) => ["COMPLETED", "CANCELLED", "NO_SHOW"].includes(a.status));

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Vet Dashboard" items={NAV_ITEMS}>
        {status === "loading" && (
          <div className="grid grid-cols-3 gap-6 mb-8">
            {[1, 2, 3].map((i) => (
              <StatCardSkeleton key={i} />
            ))}
          </div>
        )}

        {status === "error" && <ErrorState onRetry={load} />}

        {status === "ready" && appointments.length === 0 && (
          <EmptyState title="No consultations yet" description="Requests will appear here once patients book your open slots." />
        )}

        {status === "ready" && appointments.length > 0 && (
          <div className="space-y-10">
            {pending.length > 0 && (
              <section>
                <h2 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-3">
                  Awaiting Your Confirmation ({pending.length})
                </h2>
                <div className="space-y-4">
                  {pending.map((a) => (
                    <ConsultationCard key={a.id} appointment={a} onAction={handleAction} refresh={load} />
                  ))}
                </div>
              </section>
            )}

            {upcoming.length > 0 && (
              <section>
                <h2 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-3">
                  Upcoming ({upcoming.length})
                </h2>
                <div className="space-y-4">
                  {upcoming.map((a) => (
                    <ConsultationCard key={a.id} appointment={a} onAction={handleAction} refresh={load} />
                  ))}
                </div>
              </section>
            )}

            {past.length > 0 && (
              <section>
                <h2 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-3">History</h2>
                <div className="space-y-4">
                  {past.map((a) => (
                    <ConsultationCard key={a.id} appointment={a} onAction={handleAction} refresh={load} />
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </DashboardShell>
    </div>
  );
}
