import { useState } from "react";
import Panel from "../ui/Panel";
import FormField from "../ui/FormField";
import Button from "../ui/Button";
import Alert from "../ui/Alert";
import HealthBadge from "./HealthBadge";
import CitySelect from "./CitySelect";
import client from "../../api/client";
import { parseFieldErrors } from "../../utils/parseApiError";
import { checkText, collectErrors } from "../../utils/validators";

const ANIMAL_TYPES = ["COW", "GOAT", "SHEEP", "CAMEL", "BUFFALO", "OTHER"];
const PURPOSES = ["DAIRY", "MEAT", "BREEDING", "QURBANI"];
const MAX_PHOTOS = 10;
// Same limits as ListingValidationMixin on the backend.
const MIN_PRICE = 500;
const MAX_PRICE = 100000000;
const FIELDS = [
  "title", "description", "animal_type", "breed", "age_months", "weight_kg", "purpose", "listing_mode",
  "starting_price", "reserve_price", "auction_deadline", "city", "location", "uploaded_images", "uploaded_video",
];

const checkRange = (value, label, min, max) => {
  if (value === "" || value === null || value === undefined) return `${label} is required.`;
  const n = Number(value);
  if (Number.isNaN(n) || n < min || n > max) return `${label} must be between ${min.toLocaleString()} and ${max.toLocaleString()}.`;
  return null;
};

function validateListing(form, mode, images) {
  const hasReserve = form.reserve_price !== "" && form.reserve_price !== undefined && form.reserve_price !== null;
  return collectErrors({
    title: () => ((form.title || "").trim().length < 5 ? "Give the listing a title of at least 5 characters." : null),
    description: () => ((form.description || "").trim().length > 2000 ? "Description must be 2,000 characters or less." : null),
    breed: () => checkText(form.breed || "", "Breed", { max: 100, required: false }),
    age_months: () => checkRange(form.age_months, "Age (months)", 0, 360),
    weight_kg: () => checkRange(form.weight_kg, "Weight (kg)", 1, 2000),
    starting_price: () => checkRange(form.starting_price, "Price (Rs.)", MIN_PRICE, MAX_PRICE),
    reserve_price: () =>
      form.listing_mode === "AUCTION" && hasReserve && Number(form.reserve_price) < Number(form.starting_price)
        ? "The reserve can't be lower than the starting price."
        : null,
    auction_deadline: () =>
      form.listing_mode === "AUCTION" && !form.auction_deadline ? "Pick when the auction should end." : null,
    city: () => (mode === "create" && !form.city ? "Select a city." : null),
    location: () => checkText(form.location || "", "Area / village"),
    uploaded_images: () => (mode === "create" && images.length === 0 ? "Add at least one photo of the animal." : null),
  });
}

// datetime-local wants "YYYY-MM-DDTHH:MM" in local time.
const toLocalInput = (date) => {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
};

/**
 * mode: "create" | "edit"
 * initialValues: prefilled form state (edit mode)
 * onSubmit(payload): payload is FormData in create mode (needs media),
 *   a plain object in edit mode (text fields only — see note in EditListing).
 */
export default function ListingForm({ mode = "create", initialValues, onSubmit, submitLabel }) {
  const [form, setForm] = useState(
    initialValues ?? {
      title: "", description: "", animal_type: "COW", breed: "",
      age_months: "", weight_kg: "", purpose: "DAIRY",
      listing_mode: "FIXED", starting_price: "", reserve_price: "", auction_deadline: "", city: "", location: "",
    }
  );
  const [images, setImages] = useState([]);
  const [video, setVideo] = useState(null);
  const [error, setError] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [healthCheck, setHealthCheck] = useState(null);
  const [checkingHealth, setCheckingHealth] = useState(false);

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setFieldErrors((prev) => ({ ...prev, [e.target.name]: null }));
  };

  const handleImagesSelected = async (files) => {
    const photoError = (message) => setFieldErrors((prev) => ({ ...prev, uploaded_images: message }));
    photoError(null);
    if (files.length > MAX_PHOTOS) {
      photoError(`Choose up to ${MAX_PHOTOS} photos.`);
      return;
    }
    const notImage = files.find((f) => !f.type.startsWith("image/"));
    if (notImage) {
      photoError(`"${notImage.name}" isn't a photo.`);
      return;
    }
    const oversized = files.find((f) => f.size > 10 * 1024 * 1024);
    if (oversized) {
      photoError(`"${oversized.name}" is over 10MB — please choose a smaller photo.`);
      return;
    }

    setImages(files);
    setHealthCheck(null);
    if (mode !== "create" || files.length === 0) return;

    // This is a PREVIEW only — a standalone check (no listing exists
    // yet), same as the Health Center's "check any photo" tool, run here
    // just so the seller sees a result before publishing rather than
    // being surprised by it after. It has no way to write to any
    // listing's health_status (see disease_detection/serializers.py on
    // the backend — that field was removed entirely, not just unused
    // here). files[0] becomes the listing's primary image on submit (see
    // listings/serializers.py, is_primary=(i==0)), and the backend
    // screens that same primary image automatically and authoritatively
    // the moment the listing is actually created (listings/
    // health_screening.py) — this preview and that real result should
    // usually agree since it's the same photo, but the one on the
    // published listing is the one that counts.
    setCheckingHealth(true);
    try {
      const data = new FormData();
      data.append("image", files[0]);
      const { data: result } = await client.post("/disease-detection/check/", data, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setHealthCheck(result);
    } catch {
      // Non-blocking — the seller can still publish; the check simply
      // won't have run yet. It'll run again (and this time persist) right
      // after the listing is created.
    } finally {
      setCheckingHealth(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    const problems = validateListing(form, mode, images);
    setFieldErrors(problems);
    if (Object.keys(problems).length) {
      setError("Please fix the highlighted fields.");
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "create") {
        const data = new FormData();
        Object.entries(form).forEach(([key, value]) => {
          if (value !== "") data.append(key, value);
        });
        images.forEach((img) => data.append("uploaded_images", img));
        if (video) data.append("uploaded_video", video);
        await onSubmit(data, images[0]);
      } else {
        await onSubmit(form);
      }
    } catch (err) {
      const { fields, general } = parseFieldErrors(err, FIELDS, "Couldn't save this listing. Check the fields above.");
      setFieldErrors(fields);
      setError(general);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <Panel className="space-y-4">

        <FormField label="Listing Title" name="title" value={form.title} onChange={handleChange} required minLength={5} maxLength={255} error={fieldErrors.title} />
        <FormField label="Description" name="description" as="textarea" rows={3} value={form.description} onChange={handleChange} maxLength={2000} error={fieldErrors.description} />

        <div className="grid grid-cols-2 gap-3">
          <FormField label="Animal Type" name="animal_type" as="select" value={form.animal_type} onChange={handleChange}>
            {ANIMAL_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </FormField>
          <FormField label="Breed" name="breed" value={form.breed} onChange={handleChange} maxLength={100} error={fieldErrors.breed} />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <FormField label="Age (months)" name="age_months" type="number" min="0" max="360" step="1" value={form.age_months} onChange={handleChange} required error={fieldErrors.age_months} />
          <FormField label="Weight (kg)" name="weight_kg" type="number" step="0.01" min="1" max="2000" value={form.weight_kg} onChange={handleChange} required error={fieldErrors.weight_kg} />
        </div>

        <FormField label="Purpose" name="purpose" as="select" value={form.purpose} onChange={handleChange}>
          {PURPOSES.map((p) => <option key={p} value={p}>{p}</option>)}
        </FormField>

        {mode === "create" && (
          <div>
            <label className="block text-xs font-mono uppercase tracking-wide text-ink/60 mb-1">Listing Type</label>
            <div className="grid grid-cols-2 gap-2">
              {["FIXED", "AUCTION"].map((m) => (
                <button
                  type="button"
                  key={m}
                  onClick={() => setForm({ ...form, listing_mode: m })}
                  className={`py-2 text-sm border transition ${form.listing_mode === m ? "bg-ink text-paper border-ink" : "border-line text-ink/60"}`}
                >
                  {m === "FIXED" ? "Fixed Price" : "Timed Auction"}
                </button>
              ))}
            </div>
            <p className="text-xs text-ink/40 mt-1">Listing type can't be changed after creation.</p>
          </div>
        )}

        <FormField
          label={form.listing_mode === "AUCTION" ? "Minimum Bid Price" : "Price"}
          name="starting_price"
          type="number"
          step="0.01"
          min={MIN_PRICE}
          max={MAX_PRICE}
          value={form.starting_price}
          onChange={handleChange}
          required
          error={fieldErrors.starting_price}
        />

        {form.listing_mode === "AUCTION" && mode === "create" && (
          <FormField
            label="Reserve Price (optional)"
            name="reserve_price"
            type="number"
            min={form.starting_price || 500}
            value={form.reserve_price}
            onChange={handleChange}
            error={fieldErrors.reserve_price}
            hint="The lowest price you'll accept. Buyers never see it, only whether it's been met. Below it, the auction ends without a sale."
          />
        )}

        {form.listing_mode === "AUCTION" && (
          <FormField
            label="Auction Deadline"
            name="auction_deadline"
            type="datetime-local"
            value={form.auction_deadline}
            onChange={handleChange}
            min={toLocalInput(new Date(Date.now() + 60 * 60 * 1000))}
            max={toLocalInput(new Date(Date.now() + 30 * 24 * 60 * 60 * 1000))}
            hint="At least 1 hour from now, at most 30 days."
            error={fieldErrors.auction_deadline}
            required
          />
        )}

        <div className="grid grid-cols-2 gap-3">
          <CitySelect value={form.city} onChange={handleChange} required={mode === "create"} error={fieldErrors.city} />
          <FormField label="Area / Village" name="location" value={form.location} onChange={handleChange} required maxLength={255} error={fieldErrors.location} />
        </div>

        {mode === "create" && (
          <>
            <div>
              <label className="block text-xs font-mono uppercase tracking-wide text-ink/60 mb-1">
                Photos <span className="normal-case text-ink/40">(up to {MAX_PHOTOS}, 10MB each)</span>
              </label>
              <input
                type="file"
                accept="image/*"
                multiple
                onChange={(e) => handleImagesSelected(Array.from(e.target.files))}
                aria-invalid={!!fieldErrors.uploaded_images}
                className={`w-full border bg-paper px-3 py-2 text-sm ${fieldErrors.uploaded_images ? "border-clay" : "border-line"}`}
              />
              {fieldErrors.uploaded_images && <p className="text-clay text-xs mt-1">{fieldErrors.uploaded_images}</p>}
              <p className="text-xs text-ink/40 mt-1">
                Your first photo is automatically screened for Lumpy Skin Disease and Foot-and-Mouth
                Disease before publishing.
              </p>

              {checkingHealth && <p className="text-xs text-ink/50 mt-2">Checking photo quality and animal health…</p>}

              {healthCheck && !checkingHealth && (
                <div className="mt-2 border border-line bg-paper-raised p-3 space-y-1.5">
                  {healthCheck.quality_checked && !healthCheck.quality_passed ? (
                    <Alert variant="error">
                      Photo quality issue: {healthCheck.quality_issues.join(", ").replace(/_/g, " ")}.
                      Consider uploading a clearer photo before publishing.
                    </Alert>
                  ) : (
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-ink/60">AI Health Check (preview):</span>
                      <HealthBadge status={healthCheck.result} />
                      {healthCheck.model_version !== "stub" && (
                        <span className="text-xs text-ink/40">({healthCheck.confidence}% confidence)</span>
                      )}
                    </div>
                  )}
                  {healthCheck.model_version === "stub" && (
                    <p className="text-xs text-ink/40">No trained classifier connected yet — this is a placeholder result.</p>
                  )}
                </div>
              )}
            </div>
            <div>
              <label className="block text-xs font-mono uppercase tracking-wide text-ink/60 mb-1">
                Video <span className="normal-case text-ink/40">(optional, max 50MB — MP4, MOV, or WebM)</span>
              </label>
              <input
                type="file"
                accept="video/mp4,video/quicktime,video/webm"
                onChange={(e) => setVideo(e.target.files[0] ?? null)}
                className="w-full border border-line bg-paper px-3 py-2 text-sm"
              />
              {fieldErrors.uploaded_video && <p className="text-clay text-xs mt-1">{fieldErrors.uploaded_video}</p>}
            </div>
          </>
        )}

        {error && <Alert variant="error">{error}</Alert>}

        <Button type="submit" isLoading={submitting} className="w-full">
          {submitLabel}
        </Button>
      </Panel>
    </form>
  );
}
