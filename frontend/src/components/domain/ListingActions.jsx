import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import client, { API_ORIGIN } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { formatCurrency } from "../../utils/formatCurrency";
import { parseApiError } from "../../utils/parseApiError";
import Button from "../ui/Button";
import FormField from "../ui/FormField";
import Alert from "../ui/Alert";
import { ListingPhotoCard } from "./ListingCard";

/** Share via the phone's share sheet when available, else WhatsApp / copy link. */
export function ShareListing({ listing }) {
  const [copied, setCopied] = useState(false);
  // The backend share page carries the photo/price preview tags that
  // WhatsApp and Facebook read, then forwards people to the listing.
  const url = `${API_ORIGIN}/share/listings/${listing.id}/`;
  const text = `${listing.title} — ${formatCurrency(listing.starting_price)} on Farmora`;

  const share = async () => {
    if (navigator.share) {
      try {
        await navigator.share({ title: listing.title, text, url });
      } catch {
        // dismissed — nothing to do
      }
      return;
    }
    await navigator.clipboard?.writeText(url);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex gap-2">
      <Button size="compact" variant="secondary" className="flex-1" onClick={share}>
        {copied ? "Link copied" : "Share"}
      </Button>
      <a
        href={`https://wa.me/?text=${encodeURIComponent(`${text}\n${url}`)}`}
        target="_blank"
        rel="noreferrer"
        className="flex-1"
      >
        <Button size="compact" variant="secondary" className="w-full">
          WhatsApp
        </Button>
      </a>
    </div>
  );
}

const REPORT_REASONS = [
  ["SCAM", "Scam or fraud"],
  ["FAKE_LISTING", "Fake listing or wrong photos"],
  ["STOLEN_ANIMAL", "Possibly stolen animal"],
  ["SICK_ANIMAL", "Animal seems sick (not disclosed)"],
  ["PROHIBITED", "Prohibited or illegal"],
  ["ABUSE", "Abusive or harassing behaviour"],
  ["SPAM", "Spam"],
  ["OTHER", "Other"],
];

/**
 * "Report" link that expands into a short form. Target is either a
 * listing or a user. Optionally offers to block the user too.
 */
export function ReportButton({ listingId, userId, label = "Report this listing", offerBlock = false }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("SCAM");
  const [details, setDetails] = useState("");
  const [alsoBlock, setAlsoBlock] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState(null);
  const [sending, setSending] = useState(false);

  if (done) return <p className="text-xs text-ink/60">Thanks — our team will review this.</p>;

  if (!open) {
    return (
      <button
        type="button"
        className="text-xs text-ink/50 hover:text-clay underline"
        onClick={() => (user ? setOpen(true) : navigate(`/login?next=${encodeURIComponent(window.location.pathname)}`))}
      >
        {label}
      </button>
    );
  }

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setSending(true);
    try {
      await client.post("/safety/reports/", {
        ...(listingId ? { listing: listingId } : { reported_user: userId }),
        reason,
        details,
      });
      if (alsoBlock && userId) await client.post("/safety/blocks/", { blocked: userId });
      setDone(true);
    } catch (err) {
      setError(parseApiError(err, "Couldn't send the report."));
    } finally {
      setSending(false);
    }
  };

  return (
    <form onSubmit={submit} className="border border-line bg-paper p-3 space-y-2">
      {error && <Alert variant="error">{error}</Alert>}
      <FormField label="What's wrong?" as="select" value={reason} onChange={(e) => setReason(e.target.value)}>
        {REPORT_REASONS.map(([value, text]) => (
          <option key={value} value={value}>{text}</option>
        ))}
      </FormField>
      <FormField
        label="Details (optional)"
        as="textarea"
        rows={2}
        maxLength={1000}
        value={details}
        onChange={(e) => setDetails(e.target.value)}
      />
      {offerBlock && userId && (
        <label className="flex items-center gap-2 text-xs text-ink/70">
          <input type="checkbox" checked={alsoBlock} onChange={(e) => setAlsoBlock(e.target.checked)} />
          Also block this person
        </label>
      )}
      <div className="flex gap-2">
        <Button type="submit" size="compact" variant="destructive" isLoading={sending}>
          Send report
        </Button>
        <Button type="button" size="compact" variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/**
 * Owner-only status panel: why a listing was rejected, when it expires,
 * renewal, and "mark as sold" for fixed-price listings.
 */
export function OwnerListingPanel({ listing, onChange }) {
  const [error, setError] = useState(null);
  const [renewing, setRenewing] = useState(false);
  const [markingSold, setMarkingSold] = useState(false);

  const renew = async () => {
    setError(null);
    setRenewing(true);
    try {
      const { data } = await client.post(`/listings/${listing.id}/renew/`);
      onChange(data);
    } catch (err) {
      setError(parseApiError(err, "Couldn't renew this listing."));
    } finally {
      setRenewing(false);
    }
  };

  const isFixed = listing.listing_mode === "FIXED";

  return (
    <div className="mt-4 space-y-3">
      {error && <Alert variant="error">{error}</Alert>}
      {listing.status === "REJECTED" && listing.rejection_reason && (
        <Alert variant="error">
          Not approved: {listing.rejection_reason} Edit the listing to fix this and it'll be reviewed again.
        </Alert>
      )}
      {listing.status === "EXPIRED" && (
        <Alert variant="warning">This listing expired and is hidden from buyers. Renew it to put it back up for 30 days.</Alert>
      )}
      {isFixed && listing.status === "ACTIVE" && listing.expires_at && (
        <p className="text-xs text-ink/50">
          Live until {new Date(listing.expires_at).toLocaleDateString()} · {listing.view_count} views
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {listing.can_renew && (
          <Button size="compact" isLoading={renewing} onClick={renew}>
            Renew for 30 days
          </Button>
        )}
        {isFixed && listing.status === "ACTIVE" && !markingSold && (
          <Button size="compact" variant="secondary" onClick={() => setMarkingSold(true)}>
            Mark as sold
          </Button>
        )}
      </div>
      {markingSold && <MarkSoldForm listing={listing} onDone={onChange} onCancel={() => setMarkingSold(false)} />}
    </div>
  );
}

function MarkSoldForm({ listing, onDone, onCancel }) {
  const [candidates, setCandidates] = useState(null);
  const [buyer, setBuyer] = useState("");
  const [price, setPrice] = useState("");
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    client
      .get(`/listings/${listing.id}/buyer-candidates/`)
      .then(({ data }) => setCandidates(data))
      .catch(() => setCandidates([]));
  }, [listing.id]);

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      const { data } = await client.post(`/listings/${listing.id}/mark-sold/`, {
        buyer: buyer || null,
        sold_price: price || null,
      });
      onDone(data);
    } catch (err) {
      setError(parseApiError(err, "Couldn't mark this listing as sold."));
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="border border-line bg-paper-raised p-4 space-y-3">
      <p className="text-sm text-ink">Who bought it?</p>
      {error && <Alert variant="error">{error}</Alert>}
      <FormField label="Buyer" as="select" value={buyer} onChange={(e) => setBuyer(e.target.value)}>
        <option value="">Someone else / not on Farmora</option>
        {(candidates ?? []).map((c) => (
          <option key={c.id} value={c.id}>{c.name}</option>
        ))}
      </FormField>
      <p className="text-xs text-ink/50">
        Picking a buyer lets you both leave reviews. Only people who messaged you about this animal are listed.
      </p>
      <FormField label="Final price (optional)" type="number" min="0" value={price} onChange={(e) => setPrice(e.target.value)} />
      <div className="flex gap-2">
        <Button type="submit" size="compact" isLoading={saving}>
          Confirm sold
        </Button>
        <Button type="button" size="compact" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/** "Similar animals" rail under a listing. Renders nothing if there are none. */
export function SimilarListings({ listingId }) {
  const [listings, setListings] = useState([]);

  useEffect(() => {
    client
      .get(`/listings/${listingId}/similar/`)
      .then(({ data }) => setListings(data))
      .catch(() => setListings([]));
  }, [listingId]);

  if (listings.length === 0) return null;

  return (
    <section className="mt-12">
      <div className="flex items-baseline justify-between mb-4">
        <h2 className="font-display text-2xl text-ink">Similar animals</h2>
        <Link to="/" className="text-xs font-mono uppercase tracking-widest text-ink/50 hover:text-ink">
          Browse all
        </Link>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
        {listings.map((l) => (
          <ListingPhotoCard key={l.id} listing={l} />
        ))}
      </div>
    </section>
  );
}
