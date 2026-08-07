import { useEffect, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import client from "../api/client";
import { useAuctionSocket } from "../hooks/useAuctionSocket";
import { useAuth } from "../context/AuthContext";
import { parseApiError } from "../utils/parseApiError";
import { formatCurrency } from "../utils/formatCurrency";
import Header from "../components/layout/Header";
import Alert from "../components/ui/Alert";
import Button from "../components/ui/Button";
import ErrorState from "../components/ui/ErrorState";
import StatusBadge from "../components/domain/StatusBadge";
import HealthBadge from "../components/domain/HealthBadge";
import ImageGallery from "../components/domain/ImageGallery";
import CountdownTimer from "../components/domain/CountdownTimer";
import StarRating from "../components/domain/StarRating";
import Badge from "../components/ui/Badge";

export default function ListingDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [listing, setListing] = useState(null);
  const [bids, setBids] = useState([]);
  const [bidAmount, setBidAmount] = useState("");
  const [confirmingBid, setConfirmingBid] = useState(false);
  const [error, setError] = useState(null);
  const [loadError, setLoadError] = useState(false);
  const [closed, setClosed] = useState(null);
  const [justUpdated, setJustUpdated] = useState(false);
  const [justExtended, setJustExtended] = useState(false);
  const [closing, setClosing] = useState(false);

  const load = () => {
    setLoadError(false);
    Promise.all([
      client.get(`/listings/${id}/`),
      client.get(`/listings/${id}/bids/`),
    ])
      .then(([listingRes, bidsRes]) => {
        setListing(listingRes.data);
        setBids(bidsRes.data.results ?? bidsRes.data);
      })
      .catch(() => setLoadError(true));
  };

  useEffect(load, [id]);

  useAuctionSocket(id, (msg) => {
    if (msg.event === "NEW_BID") {
      setBids((prev) => [
        { amount: msg.amount, bidder_username: msg.bidder_username, created_at: msg.created_at },
        ...prev,
      ]);
      setJustUpdated(true);
      setTimeout(() => setJustUpdated(false), 1200);

      if (msg.auction_deadline) {
        setListing((prev) => (prev ? { ...prev, auction_deadline: msg.auction_deadline } : prev));
      }
      if (msg.extended) {
        setJustExtended(true);
        setTimeout(() => setJustExtended(false), 4000);
      }
    }
    if (msg.event === "AUCTION_CLOSED") {
      setClosed(msg);
    }
  });

  const currentHighest = bids[0]?.amount ?? listing?.starting_price;

  const closeListing = async () => {
    if (!window.confirm("Close this listing? It will no longer be visible to buyers, and this can't be undone.")) return;
    setClosing(true);
    try {
      const { data } = await client.post(`/listings/${id}/close/`);
      setListing(data);
    } catch (err) {
      setError(parseApiError(err, "Could not close this listing."));
    } finally {
      setClosing(false);
    }
  };

  const placeBid = async (e) => {
    e.preventDefault();
    setError(null);
    // A bid is a real-money commitment and can't be undone — require an
    // explicit second tap before it actually submits, same as eBay does.
    if (!confirmingBid) {
      setConfirmingBid(true);
      return;
    }
    try {
      await client.post(`/listings/${id}/bids/`, { amount: bidAmount });
      setBidAmount("");
      setConfirmingBid(false);
    } catch (err) {
      setError(parseApiError(err, "Could not place bid."));
      setConfirmingBid(false);
    }
  };

  if (loadError) {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <div className="max-w-3xl mx-auto px-6 py-10">
          <ErrorState title="Couldn't load this listing." onRetry={load} />
        </div>
      </div>
    );
  }

  if (!listing) {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <p className="p-6 text-ink/50 font-mono text-sm">Loading…</p>
      </div>
    );
  }

  const isAuction = listing.listing_mode === "AUCTION";
  const isOwner = user?.id === listing.seller;

  return (
    <div className="min-h-screen bg-paper">
      <Header />

      <main className="max-w-3xl mx-auto px-6 py-10">
        <Link to="/" className="font-mono text-xs uppercase tracking-widest text-ink/50 hover:text-ink">
          &larr; All Listings
        </Link>

        <div className="mt-6 grid md:grid-cols-2 gap-8">
          <div>
            <ImageGallery images={listing.images} alt={listing.title} />
            {listing.video && (
              <video controls className="w-full mt-3" src={listing.video.file}>
                Your browser doesn't support embedded video.
              </video>
            )}
          </div>

          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h1 className="font-display text-3xl text-ink">{listing.title}</h1>
              {isOwner && <StatusBadge status={listing.status} />}
              <HealthBadge status={listing.health_status} />
            </div>
            <p className="text-ink/50 mt-1">
              {listing.breed} · {listing.location} · {listing.age_months} mo · {listing.weight_kg} kg
            </p>
            <p className="text-sm text-ink/60 mt-1 flex items-center gap-2 flex-wrap">
              <span>
                Sold by <span className="font-medium text-ink">{listing.seller_username}</span>
              </span>
              {listing.seller_cnic_verified && <Badge variant="positive">Verified</Badge>}
              {listing.seller_rating_count > 0 ? (
                <>
                  <StarRating rating={Number(listing.seller_rating)} count={listing.seller_rating_count} />
                  <span>· {listing.seller_trust_level}</span>
                </>
              ) : (
                <span>· New Seller</span>
              )}
            </p>
            <p className="mt-4 text-ink/80">{listing.description}</p>

            {!isOwner && (
              <div className="mt-4">
                <Button
                  size="compact"
                  variant="secondary"
                  onClick={async () => {
                    if (!user) {
                      // Previously this just fired an unauthenticated POST
                      // that failed silently (401, no catch) — the button
                      // looked broken. Send them to log in instead, with a
                      // way back to this exact listing.
                      navigate(`/login?next=/listings/${id}`);
                      return;
                    }
                    try {
                      const { data } = await client.post("/messaging/conversations/", { listing: listing.id });
                      navigate(`/messages?c=${data.id}`);
                    } catch (err) {
                      setError(parseApiError(err, "Could not start a conversation with the seller."));
                    }
                  }}
                >
                  Contact Seller
                </Button>
              </div>
            )}

            {isOwner && listing.can_be_modified && (
              <div className="flex gap-2 mt-4">
                <Button size="compact" variant="secondary" onClick={() => navigate(`/listings/${id}/edit`)}>
                  Edit Listing
                </Button>
                <Button size="compact" variant="destructive" isLoading={closing} onClick={closeListing}>
                  Close Listing
                </Button>
              </div>
            )}
            {isOwner && !listing.can_be_modified && listing.has_bids && (
              <p className="text-xs text-ink/40 mt-2">
                This listing can no longer be edited or closed — it already has bids.
              </p>
            )}

            {closed && (
              <Alert variant="info" className="mt-4">
                {closed.winner_username
                  ? `Auction closed — Winner: ${closed.winner_username} at ${formatCurrency(closed.winning_amount)}`
                  : "Auction closed — No bids received"}
              </Alert>
            )}

            {isAuction ? (
              <div className="mt-6 border-t border-line pt-5">
                <p className="font-mono text-xs uppercase tracking-widest text-ink/50">Current highest bid</p>
                <p className={`font-mono text-4xl text-ink transition-colors ${justUpdated ? "pulse-once" : ""}`}>
                  {formatCurrency(currentHighest)}
                </p>
                <p className="font-mono text-xs uppercase tracking-widest text-ink/50 mt-3">Time remaining</p>
                <p className="font-mono text-2xl">
                  <CountdownTimer deadline={listing.auction_deadline} />
                </p>
                <p className="font-mono text-xs text-ink/40 mt-1">
                  Closes {new Date(listing.auction_deadline).toLocaleString()}
                </p>
                {justExtended && (
                  <p className="text-xs text-gold-dark mt-1">
                    ⏱ A late bid extended the deadline by 2 minutes — everyone gets a fair chance to respond.
                  </p>
                )}

                {!isOwner && !closed && listing.status === "ACTIVE" && (
                  <form onSubmit={placeBid} className="mt-4">
                    <div className="flex flex-col sm:flex-row gap-2">
                      <input
                        type="number"
                        step="0.01"
                        required
                        value={bidAmount}
                        onChange={(e) => {
                          setBidAmount(e.target.value);
                          setConfirmingBid(false);
                        }}
                        placeholder={`> ${formatCurrency(currentHighest)}`}
                        aria-label="Bid amount"
                        className="flex-1 border border-line bg-paper-raised px-3 py-2 font-mono focus:outline-none focus:border-ink"
                      />
                      {confirmingBid ? (
                        <div className="flex gap-2">
                          <Button type="submit" variant="destructive">
                            Confirm {bidAmount && formatCurrency(bidAmount)}
                          </Button>
                          <Button type="button" variant="secondary" onClick={() => setConfirmingBid(false)}>
                            Cancel
                          </Button>
                        </div>
                      ) : (
                        <Button type="submit">Place Bid</Button>
                      )}
                    </div>
                    {confirmingBid && (
                      <p className="text-xs text-ink/50 mt-2">
                        This can't be undone. Confirm you want to bid {bidAmount && formatCurrency(bidAmount)} on this listing.
                      </p>
                    )}
                  </form>
                )}
                {error && <Alert variant="error" className="mt-2">{error}</Alert>}

                <div className="mt-8">
                  <h3 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-2">Bid Ledger</h3>
                  {bids.length === 0 ? (
                    <p className="text-ink/40 text-sm py-4 border-t border-line">No bids yet — be the first.</p>
                  ) : (
                    <div className="border-t border-line" aria-live="polite">
                      {bids.map((b, i) => (
                        <div key={i} className="flex justify-between items-baseline border-b border-line py-2 text-sm">
                          <span className="text-ink/70">{b.bidder_username}</span>
                          <span className="font-mono text-ink">{formatCurrency(b.amount)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="mt-6 border-t border-line pt-5">
                <p className="font-mono text-4xl text-ink">{formatCurrency(listing.starting_price)}</p>
                {!isOwner && (
                  <p className="mt-4 text-sm text-ink/50">
                    Direct purchase isn't available yet — this feature is coming in a future update.
                  </p>
                )}
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
