import { useEffect, useState } from "react";
import client from "../../api/client";
import { formatCurrency } from "../../utils/formatCurrency";
import { parseApiError } from "../../utils/parseApiError";
import Button from "../ui/Button";
import Alert from "../ui/Alert";

/**
 * Proxy bidding — "set your maximum and walk away". The platform bids for
 * the buyer, one increment at a time, only as far as needed to stay ahead,
 * and never past the maximum. The maximum itself is private.
 */
export function MaxBidPanel({ listingId, nextValidBid }) {
  const [current, setCurrent] = useState(null); // {max_amount, is_active} or null
  const [amount, setAmount] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    client
      .get(`/listings/${listingId}/autobid/`)
      .then(({ data }) => setCurrent(data))
      .catch(() => setCurrent(null));
  }, [listingId]);

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      const { data } = await client.put(`/listings/${listingId}/autobid/`, { max_amount: amount });
      setCurrent(data.autobid);
      setResult(data.you_are_winning);
      setAmount("");
    } catch (err) {
      setError(parseApiError(err, "Couldn't set your maximum bid."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mt-4 border border-line bg-paper-raised p-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-ink">Automatic bidding</p>
          {current ? (
            <p className="text-xs text-ink/60">
              Your private maximum: <span className="font-mono">{formatCurrency(current.max_amount)}</span>
              {!current.is_active && " — outbid, raise it to stay in"}
            </p>
          ) : (
            <p className="text-xs text-ink/60">
              Set the most you'd pay. We bid for you, only as much as needed to stay ahead.
            </p>
          )}
        </div>
        {!open && (
          <Button size="compact" variant="secondary" onClick={() => setOpen(true)}>
            {current ? "Raise maximum" : "Set maximum"}
          </Button>
        )}
      </div>

      {open && (
        <form onSubmit={submit} className="mt-3 space-y-2">
          {error && <Alert variant="error">{error}</Alert>}
          <div className="flex gap-2">
            <input
              type="number"
              required
              min={nextValidBid}
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder={`At least ${formatCurrency(nextValidBid)}`}
              aria-label="Maximum bid"
              className="flex-1 border border-line bg-paper px-3 py-2 font-mono focus:outline-none focus:border-ink"
            />
            <Button type="submit" size="compact" isLoading={saving}>
              Save
            </Button>
            <Button type="button" size="compact" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
          </div>
          <p className="text-xs text-ink/50">A maximum can be raised but not lowered while the auction runs.</p>
        </form>
      )}
      {result !== null && (
        <p className={`text-xs mt-2 ${result ? "text-forest" : "text-clay"}`}>
          {result ? "You're the highest bidder." : "Another bidder's maximum is higher — consider raising yours."}
        </p>
      )}
    </div>
  );
}

/** Seller tools after an auction: report a no-show winner, then offer the runner-up. */
export function AuctionOutcomePanel({ listing, onChange }) {
  const [runnerUp, setRunnerUp] = useState(listing.runner_up ?? null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const call = async (path, confirmText) => {
    if (confirmText && !window.confirm(confirmText)) return;
    setError(null);
    setBusy(true);
    try {
      const { data } = await client.post(`/listings/${listing.id}/${path}/`);
      setRunnerUp(data.runner_up ?? null);
      onChange(data);
    } catch (err) {
      setError(parseApiError(err, "That didn't go through."));
    } finally {
      setBusy(false);
    }
  };

  if (listing.listing_mode !== "AUCTION") return null;

  return (
    <div className="mt-4 space-y-2">
      {error && <Alert variant="error">{error}</Alert>}
      {listing.status === "SOLD" && listing.winner && (
        <div className="text-xs text-ink/60">
          Winner didn't pay or collect?{" "}
          <button
            type="button"
            disabled={busy}
            className="underline text-clay"
            onClick={() =>
              call(
                "winner-no-show",
                "Report that the winner didn't complete the purchase? This cancels the sale and counts against them."
              )
            }
          >
            Report a no-show
          </button>
        </div>
      )}
      {listing.status === "CLOSED" && runnerUp && (
        <Alert variant="info">
          Offer this animal to the next bidder, {runnerUp.name}, at their highest bid of {formatCurrency(runnerUp.amount)}?{" "}
          <button type="button" disabled={busy} className="underline font-medium" onClick={() => call("second-chance")}>
            Send second-chance offer
          </button>
        </Alert>
      )}
    </div>
  );
}

/** Shown to a buyer who received a second-chance offer. */
export function SecondChanceNotice({ listing, onDeclined }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const decline = async () => {
    if (!window.confirm("Decline this offer? The seller will be told.")) return;
    setBusy(true);
    try {
      await client.post(`/listings/${listing.id}/decline-offer/`);
      onDeclined();
    } catch (err) {
      setError(parseApiError(err, "Couldn't decline the offer."));
      setBusy(false);
    }
  };

  return (
    <Alert variant="info" className="mt-4">
      The original winner didn't complete this purchase, so the seller is offering it to you at your highest bid of{" "}
      {formatCurrency(listing.sold_price)}. Message the seller to arrange it, or{" "}
      <button type="button" disabled={busy} className="underline font-medium" onClick={decline}>
        decline the offer
      </button>
      .{error && ` ${error}`}
    </Alert>
  );
}
