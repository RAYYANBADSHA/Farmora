import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import client from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import Header from "../../components/layout/Header";
import PageContainer from "../../components/layout/PageContainer";
import Panel from "../../components/ui/Panel";
import Button from "../../components/ui/Button";
import FormField from "../../components/ui/FormField";
import Alert from "../../components/ui/Alert";
import ErrorState from "../../components/ui/ErrorState";
import EmptyState from "../../components/ui/EmptyState";
import SaveVetButton from "../../components/domain/SaveVetButton";
import ReviewItem from "../../components/domain/ReviewItem";
import { formatCurrency } from "../../utils/formatCurrency";
import { parseApiError } from "../../utils/parseApiError";
import { usePageTitle } from "../../hooks/usePageTitle";

const ANIMAL_TYPES = ["", "COW", "GOAT", "SHEEP", "CAMEL", "BUFFALO", "OTHER"];

export default function VetProfile() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [vet, setVet] = useState(null);
  const [slots, setSlots] = useState([]);
  const [status, setStatus] = useState("loading");
  const [selectedSlot, setSelectedSlot] = useState(null);
  const [form, setForm] = useState({ reason: "", animal_type: "" });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  usePageTitle(vet ? `Dr. ${vet.full_name}` : null);

  const load = () => {
    setStatus("loading");
    Promise.all([client.get(`/vet/vets/${id}/`), client.get(`/vet/vets/${id}/slots/`)])
      .then(([vetRes, slotsRes]) => {
        setVet(vetRes.data);
        setSlots(slotsRes.data.results ?? slotsRes.data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, [id]);

  const [reviews, setReviews] = useState([]);
  useEffect(() => {
    client
      .get(`/reviews/seller/${id}/`, { params: { role: "VET" } })
      .then(({ data }) => setReviews(data.results ?? data))
      .catch(() => setReviews([]));
  }, [id]);

  const handleBook = async (e) => {
    e.preventDefault();
    if (!user) {
      navigate(`/login?next=${encodeURIComponent(`/health/vets/${id}`)}`);
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      await client.post("/vet/appointments/book/", {
        slot: selectedSlot.id,
        reason: form.reason,
        animal_type: form.animal_type,
      });
      navigate("/health/my-activity");
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  if (status === "loading") return <div className="min-h-screen bg-paper"><Header /></div>;
  if (status === "error" || !vet)
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <PageContainer>
          <ErrorState onRetry={load} />
        </PageContainer>
      </div>
    );

  const slotsByDate = slots.reduce((acc, slot) => {
    acc[slot.date] = acc[slot.date] || [];
    acc[slot.date].push(slot);
    return acc;
  }, {});

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer className="max-w-4xl">
        <Link to="/health/vets" className="text-sm text-ink/50 hover:text-ink">
          ← All Vets
        </Link>

        <div className="mt-4 mb-8">
          <div className="flex items-start justify-between gap-2">
            <h1 className="font-display text-3xl text-ink">Dr. {vet.full_name}</h1>
            <SaveVetButton
              vetId={vet.id}
              isSaved={vet.is_saved}
              onChange={(saved) => setVet((v) => ({ ...v, is_saved: saved }))}
              className="text-2xl"
            />
          </div>
          <p className="text-ink/60 mt-1">{vet.specialization || "General livestock care"}</p>
          <div className="flex items-center gap-4 mt-2 text-sm font-mono text-ink/70">
            <span>★ {Number(vet.rating_average).toFixed(1)} ({vet.rating_count} reviews)</span>
            <span>{vet.location || "Location not specified"}</span>
            <span>{formatCurrency(vet.consultation_fee)} / consultation</span>
          </div>
        </div>

        <div className="grid md:grid-cols-2 gap-8">
          <div>
            <h2 className="font-display text-lg text-ink mb-4">Available Slots</h2>
            {Object.keys(slotsByDate).length === 0 ? (
              <EmptyState title="No open slots right now" description="Check back soon, or try another vet." />
            ) : (
              <div className="space-y-5">
                {Object.entries(slotsByDate).map(([date, daySlots]) => (
                  <div key={date}>
                    <p className="font-mono text-xs uppercase tracking-wide text-ink/50 mb-2">{date}</p>
                    <div className="flex flex-wrap gap-2">
                      {daySlots.map((slot) => (
                        <button
                          key={slot.id}
                          onClick={() => setSelectedSlot(slot)}
                          className={`px-3 py-1.5 text-sm border transition-colors ${
                            selectedSlot?.id === slot.id
                              ? "border-ink bg-ink text-paper"
                              : "border-line text-ink hover:border-ink"
                          }`}
                        >
                          {slot.start_time.slice(0, 5)}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div>
            <h2 className="font-display text-lg text-ink mb-4">Book a Consultation</h2>
            <Panel>
              {!selectedSlot ? (
                <p className="text-sm text-ink/40">Select a slot to continue.</p>
              ) : (
                <form onSubmit={handleBook} className="space-y-4">
                  <p className="text-sm text-ink/70">
                    Booking <strong>{selectedSlot.date}</strong> at <strong>{selectedSlot.start_time.slice(0, 5)}</strong>
                  </p>

                  <FormField
                    label="Animal Type (optional)"
                    as="select"
                    value={form.animal_type}
                    onChange={(e) => setForm((f) => ({ ...f, animal_type: e.target.value }))}
                  >
                    {ANIMAL_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t ? t.charAt(0) + t.slice(1).toLowerCase() : "Not specified"}
                      </option>
                    ))}
                  </FormField>

                  <FormField
                    label="What's going on with your animal?"
                    as="textarea"
                    rows={4}
                    required
                    value={form.reason}
                    onChange={(e) => setForm((f) => ({ ...f, reason: e.target.value }))}
                    placeholder="Describe symptoms, when they started, and anything else the vet should know."
                  />

                  {error && <Alert variant="error">{error}</Alert>}

                  <Button type="submit" isLoading={submitting} className="w-full">
                    {user ? "Confirm Booking" : "Log In to Book"}
                  </Button>

                  {!user && (
                    <p className="text-xs text-ink/40 text-center">
                      You'll be asked to log in or create an account before this booking is confirmed.
                    </p>
                  )}
                </form>
              )}
            </Panel>
          </div>
        </div>

        {reviews.length > 0 && (
          <section className="mt-10 max-w-3xl">
            <h2 className="font-display text-xl text-ink mb-3">What farmers say</h2>
            <div className="space-y-3">
              {reviews.map((r) => (
                <ReviewItem key={r.id} review={r} />
              ))}
            </div>
          </section>
        )}
      </PageContainer>
    </div>
  );
}
