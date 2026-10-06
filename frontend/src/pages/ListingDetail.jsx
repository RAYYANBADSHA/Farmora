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
import RevealSellerNumber from "../components/domain/RevealSellerNumber";
import PriceRangeBadge from "../components/domain/PriceRangeBadge";
import PromoteListing from "../components/domain/PromoteListing";
import { FeaturedBadge } from "../components/domain/ListingCard";
import { OwnerListingPanel, ReportButton, ShareListing, SimilarListings } from "../components/domain/ListingActions";
import { AuctionOutcomePanel, MaxBidPanel, SecondChanceNotice } from "../components/domain/AuctionPanels";
import { usePageTitle } from "../hooks/usePageTitle";

const ANIMAL_TYPE_LABELS = {
  COW: "Cow", GOAT: "Goat", SHEEP: "Sheep", CAMEL: "Camel", BUFFALO: "Buffalo", OTHER: "Other",
};
const PURPOSE_LABELS = {
  DAIRY: "Dairy", MEAT: "Meat", BREEDING: "Breeding", QURBANI: "Qurbani",
};

export default function ListingDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [listing, setListing] = useState(null);
  const [bids, setBids] = useState([]);
  const [priceDetail, setPriceDetail] = useState(null);
  const [bidAmount, setBidAmount] = useState("");
  const [confirmingBid, setConfirmingBid] = useState(false);
  const [error, setError] = useState(null);
  const [loadError, setLoadError] = useState(false);
  const [closed, setClosed] = useState(null);
  const [justUpdated, setJustUpdated] = useState(false);
  const [justExtended, setJustExtended] = useState(false);
  const [closing, setClosing] = useState(false);

  usePageTitle(
    listing?.title,
    listing ? `${listing.title} — ${[listing.city, listing.location].filter(Boolean).join(", ")}. ${listing.description || ""}`.slice(0, 160) : undefined
  );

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

    // Separate, non-blocking request: the price prediction detail
    // (is_stub_result, model_version) isn't on the listing serializer
    // itself — only the denormalized min/max are. A listing created
    // before this module existed, or one whose signal failed for any
    // reason, simply has no prediction row yet; that's a normal 404,
    // not an error worth surfacing to the buyer.
    client
      .get(`/pricing/listings/${id}/`)
      .then(({ data }) => setPriceDetail(data))
      .catch(() => setPriceDetail(null));
  };

  useEffect(load, [id]);

  // Fire-and-forget browsing-history signal for the recommendation
  // engine (recommendations.ListingView) — deliberately not awaited or
  // surfaced to the user; a failure here should never affect the page.
  // Separate effect (not folded into load()) since it only needs to
  // fire once per listing id, independent of whether load() is re-run
  // for other reasons.
  useEffect(() => {
    if (!user) return;
    client.post(`/recommendations/track-view/${id}/`).catch(() => {});
  }, [id, user]);

  useAuctionSocket(id, (msg) => {
    if (msg.event === "NEW_BID") {
      setBids((prev) => [
        { amount: msg.amount, bidder_name: msg.bidder_name, is_auto: msg.is_auto, created_at: msg.created_at },
        ...prev,
      ]);
      setJustUpdated(true);
      setTimeout(() => setJustUpdated(false), 1200);

      if (msg.auction_deadline) {
        setListing((prev) => (prev ? { ...prev, auction_deadline: msg.auction_deadline } : prev));
      }
      if (msg.reserve_met != null) {
        setListing((prev) => (prev ? { ...prev, reserve_met: msg.reserve_met } : prev));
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
  // Mirrors the backend increment ladder (bidding/proxy.py) closely enough
  // for an input hint; the server is the authority and rejects anything lower.
  const nextValidBid = (() => {
    if (!bids[0]) return Number(listing?.starting_price ?? 0);
    const amount = Number(bids[0].amount);
    const step = amount < 25000 ? 500 : amount < 100000 ? 1000 : amount < 500000 ? 5000 : amount < 1000000 ? 10000 : 25000;
    return amount + step;
  })();
  const reserveMet = Boolean(listing?.reserve_met);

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

        <div className="mt-6 grid lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2">
            <ImageGallery images={listing.images} alt={listing.title} />
            {listing.video && (
              <video controls className="w-full mt-3" src={listing.video.file}>
                Your browser doesn't support embedded video.
              </video>
            )}

            <div className="mt-6">
              <div className="flex items-center gap-2 flex-wrap">
                <h1 className="font-display text-3xl text-ink">{listing.title}</h1>
                {isOwner && <StatusBadge status={listing.status} />}
                {listing.is_featured && <FeaturedBadge />}
                <HealthBadge status={listing.health_status} />
              </div>
              <p className="text-ink/50 mt-1">
                {[listing.city, listing.location].filter(Boolean).join(" · ")}
                {!isOwner && listing.view_count > 0 && (
                  <span className="text-ink/40"> · {listing.view_count} views</span>
                )}
              </p>
              {listing.status === "SOLD" && !isOwner && (
                <Alert variant="info" className="mt-3">This animal has been sold.</Alert>
              )}

              <p className="mt-4 text-ink/80">{listing.description}</p>

              {/* Structured facts grid — label/value pairs instead of one
                  long run-on sentence, so each detail is scannable on its
                  own rather than buried mid-paragraph. */}
              <div className="mt-6 grid grid-cols-2 border-t border-s border-line">
                {[
                  ["Animal Type", ANIMAL_TYPE_LABELS[listing.animal_type] ?? listing.animal_type],
                  ["Breed", listing.breed || "—"],
                  ["Age", `${listing.age_months} months`],
                  ["Weight", `${listing.weight_kg} kg`],
                  ["Purpose", PURPOSE_LABELS[listing.purpose] ?? listing.purpose],
                  ["Listing Type", listing.listing_mode === "AUCTION" ? "Timed Auction" : "Fixed Price"],
                  ["Listed On", new Date(listing.created_at).toLocaleDateString()],
                  ["Ad Ref#", listing.id.slice(0, 8).toUpperCase()],
                ].map(([label, value]) => (
                  <div key={label} className="border-b border-e border-line px-4 py-3">
                    <p className="font-mono text-[10px] uppercase tracking-widest text-ink/40">{label}</p>
                    <p className="text-sm text-ink mt-0.5">{value}</p>
                  </div>
                ))}
              </div>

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
              {isOwner && <OwnerListingPanel listing={listing} onChange={setListing} />}
              {isOwner && <AuctionOutcomePanel listing={listing} onChange={setListing} />}
              {!isOwner && listing.is_second_chance && user?.id === listing.winner && (
                <SecondChanceNotice listing={listing} onDeclined={() => navigate("/dashboard")} />
              )}
              {isOwner && ["ACTIVE", "PENDING_REVIEW"].includes(listing.status) && (
                <PromoteListing listing={listing} />
              )}
              {isOwner && !listing.can_be_modified && listing.has_bids && (
                <p className="text-xs text-ink/40 mt-2">
                  This listing can no longer be edited or closed — it already has bids.
                </p>
              )}

              {closed && (
                <Alert variant="info" className="mt-4">
                  {closed.winner_name
                    ? `Auction closed — Winner: ${closed.winner_name} at ${formatCurrency(closed.winning_amount)}`
                    : "Auction closed — No bids received"}
                </Alert>
              )}

              {(listing.predicted_price_min != null || priceDetail) && (
                <div className="mt-6">
                  <PriceRangeBadge
                    min={priceDetail?.predicted_price_min ?? listing.predicted_price_min}
                    max={priceDetail?.predicted_price_max ?? listing.predicted_price_max}
                    isStub={priceDetail?.is_stub_result}
                  />
                </div>
              )}

              {isAuction && (
                <div className="mt-6 border-t border-line pt-5">
                  <p className="font-mono text-xs uppercase tracking-widest text-ink/50">Current highest bid</p>
                  <p className={`font-mono text-4xl text-ink transition-colors ${justUpdated ? "pulse-once" : ""}`}>
                    {formatCurrency(currentHighest)}
                  </p>
                  {listing.has_reserve && (
                    <p className={`text-xs mt-1 ${reserveMet ? "text-forest" : "text-ink/50"}`}>
                      {reserveMet ? "Reserve price met" : "Reserve price not met yet"}
                    </p>
                  )}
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
                  {!isOwner && !closed && listing.status === "ACTIVE" && user && (
                    <MaxBidPanel listingId={listing.id} nextValidBid={nextValidBid} />
                  )}

                  <div className="mt-8">
                    <h3 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-2">Bid Ledger</h3>
                    {bids.length === 0 ? (
                      <p className="text-ink/40 text-sm py-4 border-t border-line">No bids yet — be the first.</p>
                    ) : (
                      <div className="border-t border-line" aria-live="polite">
                        {bids.map((b, i) => (
                          <div key={i} className="flex justify-between items-baseline border-b border-line py-2 text-sm">
                            <span className="text-ink/70">
                              {b.bidder_name}
                              {b.is_auto && <span className="text-ink/40 text-xs"> · automatic</span>}
                            </span>
                            <span className="font-mono text-ink">{formatCurrency(b.amount)}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Sidebar — price, contact actions, and seller details all live
              here as their own stacked cards, matching the reference
              PakWheels layout, instead of being woven into the main
              content column with everything else. */}
          <div className="lg:sticky lg:top-24 self-start space-y-4">
            <div className="border border-line bg-paper-raised p-5">
              {isAuction ? (
                <>
                  <p className="font-mono text-xs uppercase tracking-widest text-ink/50">Current highest bid</p>
                  <p className={`font-mono text-3xl text-ink transition-colors ${justUpdated ? "pulse-once" : ""}`}>
                    {formatCurrency(currentHighest)}
                  </p>
                </>
              ) : (
                <>
                  <p className="font-mono text-3xl text-ink">{formatCurrency(listing.starting_price)}</p>
                  {!isOwner && (
                    <p className="mt-1 text-xs text-ink/50">
                      Direct purchase isn't available yet — this feature is coming in a future update.
                    </p>
                  )}
                </>
              )}
            </div>

            {!isOwner && (
              <div className="border border-line bg-paper-raised p-5 space-y-2">
                <Button
                  className="w-full"
                  onClick={async () => {
                    if (!user) {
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
                <RevealSellerNumber listingId={listing.id} />
              </div>
            )}

            <div className="border border-line bg-paper-raised p-5 space-y-3">
              <ShareListing listing={listing} />
              {!isOwner && (
                <div className="space-y-2">
                  <ReportButton listingId={listing.id} />
                  <div>
                    <ReportButton userId={listing.seller} label="Report or block this seller" offerBlock />
                  </div>
                </div>
              )}
            </div>

            {/* Seller Details card */}
            <div className="border border-line bg-paper-raised p-5">
              <p className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-3">Seller Details</p>
              <Link to={`/users/${listing.seller}`} className="flex items-center gap-3 hover:opacity-80 transition">
                <div className="w-12 h-12 rounded-full bg-forest-light overflow-hidden shrink-0">
                  {listing.seller_profile_picture && (
                    <img
                      src={listing.seller_profile_picture}
                      alt={listing.seller_name}
                      className="w-full h-full object-cover"
                    />
                  )}
                </div>
                <div className="min-w-0">
                  <p className="font-medium text-ink truncate">{listing.seller_name}</p>
                  <p className="text-xs text-ink/50">
                    Member since{" "}
                    {new Date(listing.seller_member_since).toLocaleDateString(undefined, {
                      month: "short",
                      year: "numeric",
                    })}
                  </p>
                </div>
              </Link>

              <div className="flex items-center gap-2 mt-3">
                {listing.seller_cnic_verified && <Badge variant="positive">Verified</Badge>}
                {listing.seller_phone_verified && <Badge variant="neutral">Phone Verified</Badge>}
              </div>

              {listing.seller_rating_count > 0 ? (
                <p className="mt-2">
                  <StarRating rating={Number(listing.seller_rating)} count={listing.seller_rating_count} />
                  <span className="text-xs text-ink/40 ms-1">· {listing.seller_trust_level}</span>
                </p>
              ) : (
                <p className="text-xs text-ink/40 mt-2">New Seller · No reviews yet</p>
              )}

              <Link
                to={`/users/${listing.seller}`}
                className="block text-center text-xs font-mono uppercase tracking-wide text-forest hover:text-ink border-t border-line mt-3 pt-3"
              >
                View Full Profile
              </Link>
            </div>
          </div>
        </div>

        <SimilarListings listingId={listing.id} />
      </main>
    </div>
  );
}
