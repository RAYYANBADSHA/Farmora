import { useState } from "react";
import { useNavigate } from "react-router-dom";
import client from "../../api/client";
import { useAuth } from "../../context/AuthContext";

/**
 * "Watch this listing" — the eBay/Airbnb save pattern. Two jobs:
 *  1. Lets a buyer build a personal shortlist without bidding/messaging.
 *  2. The count itself is a proven urgency/trust signal on the listing —
 *     "12 watching" tells a buyer other people find this animal worth
 *     tracking, the same job a "3 people are looking at this" banner does
 *     on a hotel booking site.
 *
 * Deliberately a single toggle button (not separate watch/unwatch), so it
 * behaves exactly like the heart icon buyers already know from every other
 * marketplace: tap to save, tap again to remove.
 *
 * `compact` renders as a small icon+count chip (for listing cards in a
 * grid); the default renders as a full-width labeled button (for the
 * listing detail page, next to Place Bid / Buy Now).
 */
export default function WatchButton({ listingId, initialCount = 0, initialWatching = false, compact = false }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [count, setCount] = useState(initialCount);
  const [watching, setWatching] = useState(initialWatching);
  const [busy, setBusy] = useState(false);

  const toggle = async (e) => {
    e.preventDefault();
    e.stopPropagation();

    if (!user) {
      navigate("/login");
      return;
    }
    if (busy) return;

    // Optimistic update — a save/heart toggle should feel instant; the
    // request confirms in the background and the response is the source
    // of truth if it ever disagrees with the optimistic guess.
    const prevWatching = watching;
    const prevCount = count;
    setWatching(!prevWatching);
    setCount(prevWatching ? prevCount - 1 : prevCount + 1);
    setBusy(true);

    try {
      const { data } = await client.post(`/listings/${listingId}/watch/`);
      setWatching(data.is_watching);
      setCount(data.watch_count);
    } catch {
      setWatching(prevWatching);
      setCount(prevCount);
    } finally {
      setBusy(false);
    }
  };

  if (compact) {
    return (
      <button
        type="button"
        onClick={toggle}
        disabled={busy}
        aria-pressed={watching}
        aria-label={watching ? "Remove from watchlist" : "Watch this listing"}
        className={`flex items-center gap-1 px-2 py-1 text-xs font-mono border transition ${
          watching
            ? "border-gold-dark bg-gold/10 text-gold-dark"
            : "border-line bg-paper-raised text-ink/50 hover:border-ink/40"
        }`}
      >
        <WatchIcon filled={watching} />
        {count}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={busy}
      aria-pressed={watching}
      className={`w-full flex items-center justify-center gap-2 border py-2.5 text-sm font-medium transition ${
        watching
          ? "border-gold-dark bg-gold/10 text-gold-dark"
          : "border-ink text-ink hover:bg-ink hover:text-paper"
      }`}
    >
      <WatchIcon filled={watching} />
      {watching ? "Watching" : "Watch This Listing"}
      <span className="font-mono text-xs opacity-70">
        · {count} watching
      </span>
    </button>
  );
}

function WatchIcon({ filled }) {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M12 21s-6.7-4.35-9.3-8.1C1 10.1 1.7 6.6 4.7 5.2c2.2-1 4.6-.2 5.9 1.4l1.4 1.7 1.4-1.7c1.3-1.6 3.7-2.4 5.9-1.4 3 1.4 3.7 4.9 2 7.7C18.7 16.65 12 21 12 21z"
        fill={filled ? "currentColor" : "none"}
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}
