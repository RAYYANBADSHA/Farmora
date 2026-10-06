import { useState } from "react";
import client from "../../api/client";
import Button from "../ui/Button";
import { parseApiError } from "../../utils/parseApiError";

function StarPicker({ value, onChange }) {
  return (
    <div className="flex gap-1">
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          onClick={() => onChange(n)}
          aria-label={`${n} star${n > 1 ? "s" : ""}`}
          className={`text-2xl leading-none ${n <= value ? "text-gold" : "text-line"}`}
        >
          ★
        </button>
      ))}
    </div>
  );
}

/** onSubmitted() is called after a successful review, so the parent can remove this item from its "pending" list. */
export default function ReviewForm({ listingId, appointmentId, onSubmitted }) {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (rating === 0) {
      setError("Pick a star rating first.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      await client.post("/reviews/", {
        ...(appointmentId ? { appointment: appointmentId } : { listing: listingId }),
        rating,
        comment,
      });
      onSubmitted();
    } catch (err) {
      setError(parseApiError(err, "Could not submit review."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={submit} className="mt-2 space-y-2">
      {error && <p className="text-clay text-xs">{error}</p>}
      <StarPicker value={rating} onChange={setRating} />
      <textarea
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder="Optional comment about this transaction…"
        rows={2}
        className="w-full border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink"
      />
      <Button type="submit" size="compact" isLoading={submitting}>
        Submit Review
      </Button>
    </form>
  );
}
