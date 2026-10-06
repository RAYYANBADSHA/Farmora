import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import PageContainer from "../../components/layout/PageContainer";
import Panel from "../../components/ui/Panel";
import Button from "../../components/ui/Button";
import Alert from "../../components/ui/Alert";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import AppointmentStatusBadge from "../../components/domain/AppointmentStatusBadge";
import SaveVetButton from "../../components/domain/SaveVetButton";
import { formatCurrency } from "../../utils/formatCurrency";
import { parseApiError } from "../../utils/parseApiError";
import { goToCheckout, downloadProtectedFile } from "../../utils/checkout";
import { usePageTitle } from "../../hooks/usePageTitle";

const TABS = ["Appointments", "Diet Plans", "Saved Vets"];

function AppointmentCard({ appointment, onAction }) {
  const navigate = useNavigate();
  const canPay = appointment.status === "CONFIRMED" && appointment.payment_status === "UNPAID";
  const canJoin = appointment.status === "CONFIRMED" && appointment.payment_status === "PAID";
  const canCancel = ["PENDING", "CONFIRMED"].includes(appointment.status);

  return (
    <Panel className="flex flex-col md:flex-row md:items-center justify-between gap-4">
      <div>
        <div className="flex items-center gap-2">
          <h3 className="font-display text-lg text-ink">Dr. {appointment.vet_name}</h3>
          <AppointmentStatusBadge status={appointment.status} />
        </div>
        <p className="text-sm text-ink/60 mt-1">{appointment.reason}</p>
        <p className="text-xs text-ink/40 mt-1 font-mono">
          {appointment.slot_detail?.date} at {appointment.slot_detail?.start_time?.slice(0, 5)} ·{" "}
          {formatCurrency(appointment.consultation_fee)} ({appointment.payment_status.toLowerCase().replace("_", " ")})
        </p>
        {appointment.status === "CANCELLED" && appointment.cancel_reason && (
          <p className="text-xs text-clay mt-1">Reason: {appointment.cancel_reason}</p>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        {canPay && (
          <Button size="compact" onClick={() => onAction(appointment.id, "pay")}>
            Pay {formatCurrency(appointment.consultation_fee)}
          </Button>
        )}
        {canJoin && (
          <Button size="compact" onClick={() => navigate(`/consultation/${appointment.id}/room`)}>
            Join Consultation
          </Button>
        )}
        {appointment.prescription?.has_pdf && (
          <Button size="compact" variant="secondary" onClick={() => onAction(appointment.id, "prescription")}>
            Download Prescription
          </Button>
        )}
        {canCancel && (
          <Button size="compact" variant="destructive" onClick={() => onAction(appointment.id, "cancel")}>
            Cancel
          </Button>
        )}
      </div>
    </Panel>
  );
}

function DietPlanCard({ plan }) {
  return (
    <Panel>
      <div className="flex items-center justify-between">
        <h3 className="font-display text-lg text-ink">
          {plan.animal_type_display} · {plan.purpose_display}
        </h3>
        <span className="font-mono text-xs text-ink/40">{new Date(plan.created_at).toLocaleDateString()}</span>
      </div>
      {plan.listing_title && <p className="text-xs text-ink/40 mt-1">From listing: {plan.listing_title}</p>}
      <dl className="grid grid-cols-2 sm:grid-cols-3 gap-3 mt-4">
        {[
          ["Green Fodder", `${plan.green_fodder_kg} kg`],
          ["Dry Fodder", `${plan.dry_fodder_kg} kg`],
          ["Concentrate", `${plan.concentrate_kg} kg`],
          ["Water", `${plan.water_liters} L`],
          ["Weight Gain", `${plan.expected_weight_gain_kg_per_month} kg/mo`],
        ].map(([label, value]) => (
          <div key={label}>
            <dt className="text-[11px] font-mono uppercase text-ink/40">{label}</dt>
            <dd className="text-sm text-ink">{value}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}

function SavedVetCard({ saved, onUnsave }) {
  const vet = saved.vet;
  return (
    <Panel className="flex items-center justify-between gap-4">
      <div>
        <h3 className="font-display text-lg text-ink">Dr. {vet.full_name}</h3>
        <p className="text-sm text-ink/60 mt-1">{vet.specialization || "General livestock care"}</p>
        <p className="text-xs text-ink/40 mt-1 font-mono">
          ★ {Number(vet.rating_average).toFixed(1)} ({vet.rating_count}) · {formatCurrency(vet.consultation_fee)}
        </p>
      </div>
      <div className="flex items-center gap-3">
        <SaveVetButton vetId={vet.id} isSaved={true} onChange={(saved) => !saved && onUnsave(vet.id)} />
        <Link to={`/health/vets/${vet.id}`}>
          <Button size="compact" variant="secondary">
            View & Book
          </Button>
        </Link>
      </div>
    </Panel>
  );
}

export default function MyHealthActivity() {
  usePageTitle("My health activity");
  const [tab, setTab] = useState("Appointments");
  const [appointments, setAppointments] = useState([]);
  const [dietPlans, setDietPlans] = useState([]);
  const [savedVets, setSavedVets] = useState([]);
  const [status, setStatus] = useState("loading");
  const [actionError, setActionError] = useState("");

  const load = () => {
    setStatus("loading");
    Promise.all([
      client.get("/vet/appointments/mine/"),
      client.get("/nutrition/history/"),
      client.get("/vet/saved/"),
    ])
      .then(([apptRes, dietRes, savedRes]) => {
        setAppointments(apptRes.data.results ?? apptRes.data);
        setDietPlans(dietRes.data.results ?? dietRes.data);
        setSavedVets(savedRes.data.results ?? savedRes.data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, []);

  const handleAction = async (id, action) => {
    setActionError("");
    try {
      if (action === "pay") {
        // Leaves the app for the payment gateway; the appointment flips to
        // PAID only when the gateway's signed callback reaches the backend.
        const { data } = await client.post("/payments/consultation/checkout/", { appointment: id });
        goToCheckout(data.checkout);
        return;
      }
      if (action === "prescription") {
        await downloadProtectedFile(`/vet/appointments/${id}/prescription/pdf/`, `prescription_${id.slice(0, 8)}.pdf`);
        return;
      }
      if (action === "cancel") await client.post(`/vet/appointments/${id}/action/`, { action: "cancel" });
      load();
    } catch (err) {
      setActionError(parseApiError(err, "That didn't go through — please try again."));
    }
  };

  const handleUnsave = async (vetId) => {
    setActionError("");
    setSavedVets((prev) => prev.filter((s) => s.vet.id !== vetId));
    try {
      await client.delete(`/vet/saved/${vetId}/`);
    } catch (err) {
      setActionError(parseApiError(err, "Couldn't remove that vet — please try again."));
      load();
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer>
        <div className="mb-8">
          <Link to="/health" className="text-sm text-ink/50 hover:text-ink">
            ← Health Center
          </Link>
          <h1 className="font-display text-3xl text-ink mt-2">My Health Activity</h1>
        </div>

        <div className="flex gap-1 border-b border-line mb-6">
          {TABS.map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`px-4 py-2 text-sm border-b-2 -mb-px transition-colors ${
                tab === t ? "border-ink text-ink" : "border-transparent text-ink/50 hover:text-ink"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        {status === "loading" && <p className="text-ink/40 text-sm">Loading…</p>}
        {status === "error" && <ErrorState onRetry={load} />}
        {actionError && (
          <div className="mb-4">
            <Alert variant="error">{actionError}</Alert>
          </div>
        )}

        {status === "ready" && tab === "Appointments" && (
          appointments.length === 0 ? (
            <EmptyState
              title="No appointments yet"
              description="Book a vet consultation from the Health Center."
              action={
                <Link to="/health/vets">
                  <Button size="compact">Browse Vets</Button>
                </Link>
              }
            />
          ) : (
            <div className="space-y-4">
              {appointments.map((a) => (
                <AppointmentCard key={a.id} appointment={a} onAction={handleAction} />
              ))}
            </div>
          )
        )}

        {status === "ready" && tab === "Diet Plans" && (
          dietPlans.length === 0 ? (
            <EmptyState
              title="No saved diet plans yet"
              description="Use the Diet Advisor to generate a feeding plan."
              action={
                <Link to="/health/diet-advisor">
                  <Button size="compact">Diet Advisor</Button>
                </Link>
              }
            />
          ) : (
            <div className="space-y-4">
              {dietPlans.map((p) => (
                <DietPlanCard key={p.id} plan={p} />
              ))}
            </div>
          )
        )}

        {status === "ready" && tab === "Saved Vets" && (
          savedVets.length === 0 ? (
            <EmptyState
              title="No saved vets yet"
              description="Tap the star on a vet's profile to save them for later."
              action={
                <Link to="/health/vets">
                  <Button size="compact">Browse Vets</Button>
                </Link>
              }
            />
          ) : (
            <div className="space-y-4">
              {savedVets.map((s) => (
                <SavedVetCard key={s.id} saved={s} onUnsave={handleUnsave} />
              ))}
            </div>
          )
        )}
      </PageContainer>
    </div>
  );
}
