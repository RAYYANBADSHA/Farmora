import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import PageContainer from "../../components/layout/PageContainer";
import Panel from "../../components/ui/Panel";
import Button from "../../components/ui/Button";
import Alert from "../../components/ui/Alert";
import HealthBadge from "../../components/domain/HealthBadge";
import { parseApiError } from "../../utils/parseApiError";
import { usePageTitle } from "../../hooks/usePageTitle";

const RESULT_COPY = {
  HEALTHY: {
    tone: "This photo doesn't show the visual signs this screening looks for.",
    detail: "This is a preliminary screening, not a diagnosis — a vet visit is still the right call if your animal is acting unwell.",
  },
  LSD: {
    tone: "This photo shows patterns consistent with Lumpy Skin Disease.",
    detail: "This is a screening result, not a diagnosis. Book a vet consultation so a professional can confirm and advise on treatment.",
  },
  FMD: {
    tone: "This photo shows patterns consistent with Foot-and-Mouth Disease.",
    detail: "This is a screening result, not a diagnosis. Book a vet consultation so a professional can confirm and advise on treatment.",
  },
  INCONCLUSIVE: {
    tone: "This screening couldn't reach a confident result from this photo.",
    detail: "Try a clearer, well-lit close-up of the affected area — or skip straight to a vet consultation if you're concerned.",
  },
  NOT_SCREENED: {
    tone: "This screening only covers cattle right now — it was not run on this photo.",
    detail: "The trained model was built and validated on cattle images only. Running it on another species would just produce a confident-looking guess with no real basis, so we don't.",
  },
};

const QUALITY_ISSUE_COPY = {
  // Local cattle gate (backend disease_detection/species_gate.py) — independent of Vision.
  not_cattle: "This doesn't look like a photo of cattle (a cow, bull or calf), so no screening was run. Please show the animal's body or head clearly in the frame — a close-up of only a patch of skin may not be recognised.",
  species_check_unavailable: "",
  human_subject_detected: "This looks like a photo of a person, not an animal.",
  non_cattle_species_detected: "This looks like a different species than the one selected — this screening only covers cattle.",
  no_animal_detected: "No animal was detected in this photo.",
  image_too_blurry: "This photo is too blurry to analyze.",
  resolution_too_low: "This photo's resolution is too low to analyze.",
  poor_lighting: "This photo's lighting makes it hard to analyze.",
  unreadable_image: "This file couldn't be read as an image.",
  quality_check_unavailable_try_again: "The quality check couldn't run for this photo — please try again in a moment.",
  quality_check_unavailable: "The quality check couldn't run for this photo — please try again in a moment.",
};

function ResultCard({ report }) {
  const copy = RESULT_COPY[report.result] ?? RESULT_COPY.INCONCLUSIVE;
  const needsVet = report.result !== "HEALTHY" && report.result !== "NOT_SCREENED";

  return (
    <Panel className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="font-display text-lg text-ink">Screening Result</h3>
        <HealthBadge status={report.result} />
      </div>

      {report.model_version === "stub" && (
        <Alert variant="warning">
          No trained classifier is connected yet — this result is a placeholder (0% confidence,
          always "Needs Review"), not a real screening. See the project README for how to train one.
        </Alert>
      )}

      {report.model_version && report.model_version.startsWith("mobilenetv2-torch") && (
        <Alert variant="info">
          This screening is a MobileNetV2 model fine-tuned on roughly 6,500 curated cattle photos
          (about 2,900 healthy, 2,700 LSD, 900 FMD). On a held-out test set it never trained on,
          it correctly recognized FMD 97% of the time — the number that matters most, since missing
          a genuinely sick animal is the costly mistake for a screening tool. Still: it's cattle-only
          (see the species note if this isn't a cow) and a screening aid, not a diagnosis — treat any
          non-Healthy or "Needs Review" result as a reason to consult a vet.
        </Alert>
      )}

      {report.model_version && report.model_version.startsWith("rf-engineered-features") && (
        <Alert variant="info">
          This result came from an older classifier trained on a modest dataset (roughly 500
          Healthy, 400 LSD, and only ~80 FMD photos) — it's reasonably reliable for Healthy vs.
          LSD, but with so few FMD examples it's cautious about calling FMD confidently. Treat any
          non-Healthy result as a reason to consult a vet either way.
        </Alert>
      )}

      {report.result === "NOT_SCREENED" && (
        <>
          <p className="text-ink">{RESULT_COPY.NOT_SCREENED.tone}</p>
          <p className="text-xs text-ink/40">{RESULT_COPY.NOT_SCREENED.detail}</p>
        </>
      )}

      {report.quality_checked && !report.quality_passed && (
        <Alert variant="error">
          {report.quality_issues.map((issue) => QUALITY_ISSUE_COPY[issue] ?? issue.replace(/_/g, " ")).filter(Boolean).join(" ")}
          {" "}Try a clearer, closer photo with the animal clearly visible.
        </Alert>
      )}

      {report.result !== "NOT_SCREENED" && report.model_version !== "stub" && (report.quality_passed ?? true) && (
        <>
          <p className="text-ink">{copy.tone}</p>
          <p className="text-sm text-ink/60">Confidence: {report.confidence}%</p>
          {report.probabilities && Object.keys(report.probabilities).length > 0 && (
            <div className="space-y-1">
              {Object.entries(report.probabilities).map(([label, pct]) => (
                <div key={label} className="flex items-center gap-2">
                  <span className="font-mono text-xs w-16 text-ink/50">{label}</span>
                  <div className="flex-1 h-1.5 bg-line">
                    <div className="h-full bg-ink/40" style={{ width: `${pct}%` }} />
                  </div>
                  <span className="font-mono text-xs w-12 text-end text-ink/50">{pct}%</span>
                </div>
              ))}
            </div>
          )}
          <p className="text-xs text-ink/40">{copy.detail}</p>
        </>
      )}

      {needsVet && (
        <Link to="/health/vets">
          <Button size="compact">Book a Vet Consultation</Button>
        </Link>
      )}
    </Panel>
  );
}

export default function DiseaseCheck() {
  usePageTitle("Disease check");
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [report, setReport] = useState(null);
  const [history, setHistory] = useState([]);
  const fileInputRef = useRef(null);

  useEffect(() => {
    client.get("/disease-detection/mine/").then(({ data }) => setHistory(data.results ?? data)).catch(() => {});
  }, []);

  const handleFileChange = (e) => {
    const selected = e.target.files[0];
    if (selected && selected.size > 10 * 1024 * 1024) {
      setError("That photo is over 10MB — please upload a smaller one.");
      e.target.value = "";
      return;
    }
    setFile(selected);
    setReport(null);
    setError(null);
    setPreview(selected ? URL.createObjectURL(selected) : null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!file) return;
    setSubmitting(true);
    setError(null);
    try {
      // No `listing` field — this endpoint is standalone-only. A
      // listing's own health badge is set automatically, server-side,
      // from its own photo when it's created (see backend
      // listings/health_screening.py); there is no way to point this
      // self-check at a listing at all anymore, by design — see
      // disease_detection/serializers.py's docstring on the backend for
      // why (this used to let a seller screen one photo and attach the
      // result to a different listing).
      //
      // No species is sent: the backend's local cattle gate
      // (disease_detection/species_gate.py) checks the photo itself and
      // returns NOT_SCREENED for anything that isn't cattle.
      const data = new FormData();
      data.append("image", file);
      const { data: result } = await client.post("/disease-detection/check/", data, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setReport(result);
      setHistory((prev) => [result, ...prev]);
    } catch (err) {
      setError(parseApiError(err, "Could not analyze that image — please try again."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer>
        <Link to="/health" className="text-sm text-ink/50 hover:text-ink">
          ← Health Center
        </Link>
        <span className="block font-mono text-[11px] uppercase tracking-widest text-gold-dark mt-4">Health Center</span>
        <h1 className="font-display text-3xl text-ink mt-2 mb-2">Check Animal Health</h1>
        <p className="text-ink/60 max-w-2xl mb-8">
          Upload a clear, well-lit photo of the animal — ideally a close-up of any visible skin or mouth/hoof
          area of concern. This is a preliminary screening, not a substitute for a vet's diagnosis.
        </p>
        <p className="text-ink/40 text-sm max-w-2xl mb-8">
          This is a private, personal check — the result stays here and is never shown to buyers.
          If you're listing this animal for sale, its buyer-facing health badge is generated
          automatically from the listing's own photo when you publish it, not from anything checked here.
        </p>

        <div className="grid md:grid-cols-2 gap-8">
          <Panel>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm text-ink/70 mb-1">Photo</label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={handleFileChange}
                  ref={fileInputRef}
                  required
                  className="w-full border border-line bg-paper px-3 py-2 text-sm"
                />
              </div>

              {preview && (
                <img src={preview} alt="Selected preview" className="w-full max-h-64 object-cover border border-line" />
              )}

              {error && <Alert variant="error">{error}</Alert>}

              <Button type="submit" isLoading={submitting} disabled={!file}>
                Analyze Photo
              </Button>
            </form>
          </Panel>

          <div>
            {report ? (
              <ResultCard report={report} />
            ) : (
              <Panel className="text-sm text-ink/40">Your result will appear here once you analyze a photo.</Panel>
            )}
          </div>
        </div>

        {history.length > 0 && (
          <div className="mt-12">
            <h3 className="font-display text-xl text-ink mb-4">Recent Checks</h3>
            <p className="text-xs text-ink/40 mb-2">Click any check to see its full result above.</p>
            <div className="border-t border-line">
              {history.map((r) => (
                <button
                  key={r.id}
                  onClick={() => {
                    // Show the earlier check's photo where uploads preview,
                    // and clear any picked file so "Analyze" can't re-run
                    // a different photo against this result.
                    setReport(r);
                    setPreview(r.image);
                    setFile(null);
                    setError(null);
                    if (fileInputRef.current) fileInputRef.current.value = "";
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                  className="w-full flex items-center justify-between gap-4 border-b border-line py-3 text-start hover:bg-paper-raised transition"
                >
                  <div className="flex items-center gap-3">
                    <img src={r.image} alt="" className="w-12 h-12 object-cover border border-line" />
                    <span className="text-xs text-ink/40 font-mono">{new Date(r.created_at).toLocaleDateString()}</span>
                  </div>
                  <HealthBadge status={r.result} />
                </button>
              ))}
            </div>
          </div>
        )}
      </PageContainer>
    </div>
  );
}
