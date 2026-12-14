import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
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
import { downloadProtectedFile } from "../../utils/checkout";
import { usePageTitle } from "../../hooks/usePageTitle";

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
  const navigate = useNavigate();
  const [showPrescriptionForm, setShowPrescriptionForm] = useState(false);
  const [declining, setDeclining] = useState(false);
  const [reason, setReason] = useState("");
  const [fileError, setFileError] = useState("");

  const isDecline = appointment.status === "PENDING";
  const declineLabel = isDecline ? "Decline" : "Cancel";

  const confirmDecline = () => {
    onAction(appointment.id, "cancel", reason);
    setDeclining(false);
    setReason("");
  };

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
            {formatCurrency(appointment.consultation_fee)} ({appointment.payment_status.toLowerCase().replace("_", " ")})
          </p>
        </div>
        <div className="flex flex-col gap-2 shrink-0">
          {appointment.status === "PENDING" && (
            <>
              <Button size="compact" onClick={() => onAction(appointment.id, "confirm")}>
                Confirm
              </Button>
              {!declining && (
                <Button size="compact" variant="destructive" onClick={() => setDeclining(true)}>
                  Decline
                </Button>
              )}
            </>
          )}
          {appointment.status === "CONFIRMED" && (
            <>
              {appointment.payment_status === "PAID" ? (
                <Button size="compact" onClick={() => navigate(`/consultation/${appointment.id}/room`)}>
                  Join Consultation
                </Button>
              ) : (
                <p className="text-xs text-ink/50 max-w-[10rem]">Video call unlocks once the patient pays.</p>
              )}
              <Button size="compact" variant="secondary" onClick={() => onAction(appointment.id, "complete")}>
                Mark Complete
              </Button>
              {!declining && (
                <Button size="compact" variant="destructive" onClick={() => setDeclining(true)}>
                  Cancel
                </Button>
              )}
            </>
          )}
          {appointment.status === "COMPLETED" && !appointment.prescription && (
            <Button size="compact" variant="secondary" onClick={() => setShowPrescriptionForm((s) => !s)}>
              {showPrescriptionForm ? "Close" : "Write Prescription"}
            </Button>
          )}
          {appointment.has_symptom_image && (
            <Button
              size="compact"
              variant="secondary"
              onClick={() =>
                downloadProtectedFile(
                  `/vet/appointments/${appointment.id}/symptom-image/`,
                  `symptoms_${appointment.id.slice(0, 8)}`
                ).catch(() => setFileError("Couldn't load that file — please try again."))
              }
            >
              Symptom Photo
            </Button>
          )}
          {appointment.prescription?.has_pdf && (
            <Button
              size="compact"
              variant="secondary"
              onClick={() =>
                downloadProtectedFile(
                  `/vet/appointments/${appointment.id}/prescription/pdf/`,
                  `prescription_${appointment.id.slice(0, 8)}.pdf`
                ).catch(() => setFileError("Couldn't load that file — please try again."))
              }
            >
              View Prescription
            </Button>
          )}
        </div>
      </div>
      {fileError && <p className="text-xs text-clay mt-2">{fileError}</p>}
      {declining && (
        <div className="mt-4 border-t border-line pt-4 space-y-2">
          <p className="text-xs text-ink/50">
            Let the patient know why (optional) — they'll see this on their end.
          </p>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={2}
            placeholder={isDecline ? "e.g. Fully booked this week, please rebook." : "e.g. Emergency came up, sorry for the short notice."}
            className="w-full border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink"
          />
          <div className="flex gap-2">
            <Button size="compact" variant="destructive" onClick={confirmDecline}>
              Confirm {declineLabel}
            </Button>
            <Button size="compact" variant="secondary" onClick={() => { setDeclining(false); setReason(""); }}>
              Never Mind
            </Button>
          </div>
        </div>
      )}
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

/** What the vet has earned through Farmora, been paid, and is still owed. */
function EarningsSummary() {
  const [earnings, setEarnings] = useState(null);
  useEffect(() => {
    client.get("/payments/vet/earnings/").then(({ data }) => setEarnings(data)).catch(() => {});
  }, []);
  if (!earnings) return null;
  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-8 pb-6 border-b border-line">
      {[
        ["Paid consultations", earnings.consultations_paid],
        ["Your earnings", formatCurrency(earnings.net_earned)],
        ["Paid out to you", formatCurrency(earnings.paid_out)],
        ["Balance owed", formatCurrency(earnings.balance_owed)],
      ].map(([label, value]) => (
        <div key={label}>
          <p className="font-mono text-[10px] uppercase tracking-widest text-ink/50">{label}</p>
          <p className="font-mono text-xl text-ink">{value}</p>
        </div>
      ))}
    </div>
  );
}

export default function VetDashboard() {
  usePageTitle("Vet dashboard");
  const [appointments, setAppointments] = useState([]);
  const [status, setStatus] = useState("loading");
  const [actionError, setActionError] = useState("");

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

  const handleAction = async (id, action, reason) => {
    setActionError("");
    try {
      await client.post(`/vet/appointments/${id}/action/`, reason ? { action, reason } : { action });
      load();
    } catch (err) {
      setActionError(parseApiError(err, "That didn't go through — please try again."));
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
        <EarningsSummary />
        {actionError && (
          <div className="mb-6">
            <Alert variant="error">{actionError}</Alert>
          </div>
        )}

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
