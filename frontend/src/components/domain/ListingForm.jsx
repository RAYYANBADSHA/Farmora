import { useState } from "react";
import Panel from "../ui/Panel";
import FormField from "../ui/FormField";
import Button from "../ui/Button";
import Alert from "../ui/Alert";
import { parseApiError } from "../../utils/parseApiError";

const ANIMAL_TYPES = ["COW", "GOAT", "SHEEP", "CAMEL", "BUFFALO", "OTHER"];
const PURPOSES = ["DAIRY", "MEAT", "BREEDING", "QURBANI"];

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
      listing_mode: "FIXED", starting_price: "", auction_deadline: "", location: "",
    }
  );
  const [images, setImages] = useState([]);
  const [video, setVideo] = useState(null);
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    if (mode === "create" && images.length === 0) {
      setError("Add at least one photo of the animal before publishing.");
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
        await onSubmit(data);
      } else {
        await onSubmit(form);
      }
    } catch (err) {
      setError(parseApiError(err, "Couldn't save this listing. Check the fields above."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <Panel className="space-y-4">
        {error && <Alert variant="error">{error}</Alert>}

        <FormField label="Listing Title" name="title" value={form.title} onChange={handleChange} required />
        <FormField label="Description" name="description" as="textarea" rows={3} value={form.description} onChange={handleChange} />

        <div className="grid grid-cols-2 gap-3">
          <FormField label="Animal Type" name="animal_type" as="select" value={form.animal_type} onChange={handleChange}>
            {ANIMAL_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </FormField>
          <FormField label="Breed" name="breed" value={form.breed} onChange={handleChange} />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <FormField label="Age (months)" name="age_months" type="number" min="0" value={form.age_months} onChange={handleChange} required />
          <FormField label="Weight (kg)" name="weight_kg" type="number" step="0.01" min="0" value={form.weight_kg} onChange={handleChange} required />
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
          min="0"
          value={form.starting_price}
          onChange={handleChange}
          required
        />

        {form.listing_mode === "AUCTION" && (
          <FormField
            label="Auction Deadline"
            name="auction_deadline"
            type="datetime-local"
            value={form.auction_deadline}
            onChange={handleChange}
            required
          />
        )}

        <FormField label="Location" name="location" value={form.location} onChange={handleChange} required />

        {mode === "create" && (
          <>
            <div>
              <label className="block text-xs font-mono uppercase tracking-wide text-ink/60 mb-1">Photos</label>
              <input
                type="file"
                accept="image/*"
                multiple
                onChange={(e) => setImages(Array.from(e.target.files))}
                className="w-full border border-line bg-paper px-3 py-2 text-sm"
              />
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
            </div>
          </>
        )}

        <Button type="submit" isLoading={submitting} className="w-full">
          {submitLabel}
        </Button>
      </Panel>
    </form>
  );
}
