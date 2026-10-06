import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import { StatCardSkeleton } from "../../components/ui/Skeleton";
import StatusBadge from "../../components/domain/StatusBadge";
import ReviewForm from "../../components/domain/ReviewForm";
import { formatCurrency } from "../../utils/formatCurrency";
import { usePageTitle } from "../../hooks/usePageTitle";

function Stat({ label, value }) {
  return (
    <div>
      <p className="font-mono text-xs uppercase tracking-widest text-ink/50">{label}</p>
      <p className="font-mono text-2xl text-ink">{value}</p>
    </div>
  );
}

/**
 * One account, one dashboard — anyone can list an animal and place a bid
 * from the same profile, same as OLX/Daraz/eBay. This replaces the old
 * BuyerDashboard + SellerDashboard split, which locked an account into
 * only one side of a transaction.
 */
export default function AccountDashboard() {
  usePageTitle("My account");
  const [listings, setListings] = useState([]);
  const [listingsStatus, setListingsStatus] = useState("loading");
  const [bids, setBids] = useState([]);
  const [bidsStatus, setBidsStatus] = useState("loading");
  const [pendingReviews, setPendingReviews] = useState([]);
  const [reviewingId, setReviewingId] = useState(null);

  const loadListings = () => {
    setListingsStatus("loading");
    client
      .get("/listings/mine/")
      .then(({ data }) => {
        setListings(data.results ?? data);
        setListingsStatus("ready");
      })
      .catch(() => setListingsStatus("error"));
  };

  const loadBids = () => {
    setBidsStatus("loading");
    client
      .get("/listings/mine/bids/")
      .then(({ data }) => {
        setBids(data.results ?? data);
        setBidsStatus("ready");
      })
      .catch(() => setBidsStatus("error"));
  };

  const loadPendingReviews = () => {
    client.get("/reviews/mine/pending/").then(({ data }) => setPendingReviews(data));
  };

  useEffect(loadListings, []);
  useEffect(loadBids, []);
  useEffect(loadPendingReviews, []);

  const activeCount = listings.filter((l) => l.status === "ACTIVE").length;
  const pendingCount = listings.filter((l) => l.status === "PENDING_REVIEW").length;
  const soldCount = listings.filter((l) => l.status === "SOLD").length;
  const winningCount = bids.filter((b) => b.is_winning && b.listing_status === "ACTIVE").length;

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="max-w-6xl mx-auto px-6 py-8">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-8">
          <h1 className="font-display text-2xl text-ink">My Account</h1>
          <div className="flex items-center gap-4">
            <Link to="/billing" className="text-sm text-ink/70 hover:text-ink">
              Payments
            </Link>
            <Link to="/listings/new">
              <Button size="compact">List an Animal</Button>
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-6 mb-10 pb-8 border-b border-line">
          {listingsStatus === "loading" || bidsStatus === "loading" ? (
            [1, 2, 3, 4, 5].map((i) => <StatCardSkeleton key={i} />)
          ) : (
            <>
              <Stat label="Active Listings" value={activeCount} />
              <Stat label="Pending Review" value={pendingCount} />
              <Stat label="Sold" value={soldCount} />
              <Stat label="Currently Winning" value={winningCount} />
              <Stat label="Total Bids" value={bids.length} />
            </>
          )}
        </div>

        {pendingReviews.length > 0 && (
          <div className="mb-10">
            <h3 className="font-display text-xl text-ink mb-4">Leave a Review</h3>
            <div className="border-t border-line">
              {pendingReviews.map((p) => {
                const key = p.listing_id ?? p.appointment_id;
                const who = { SELLER: "Sold by", BUYER: "Bought by", VET: "With Dr." }[p.reviewee_role];
                return (
                  <div key={key} className="border-b border-line py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-ink">{p.listing_title}</p>
                        <p className="text-xs text-ink/40">
                          {who} {p.counterpart_name}
                        </p>
                      </div>
                      {reviewingId !== key && (
                        <button
                          type="button"
                          onClick={() => setReviewingId(key)}
                          className="text-forest text-sm font-medium"
                        >
                          Leave a Review
                        </button>
                      )}
                    </div>
                    {reviewingId === key && (
                      <ReviewForm
                        listingId={p.listing_id}
                        appointmentId={p.appointment_id}
                        onSubmitted={() => {
                          setPendingReviews((prev) => prev.filter((x) => (x.listing_id ?? x.appointment_id) !== key));
                          setReviewingId(null);
                        }}
                      />
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <div className="mb-10">
          <h3 className="font-display text-xl text-ink mb-4">My Listings</h3>

          {listingsStatus === "error" && <ErrorState onRetry={loadListings} />}

          {listingsStatus === "ready" && listings.length === 0 && (
            <EmptyState
              title="You haven't listed any animals yet."
              description="Create your first listing to start selling on Farmora."
              action={
                <Link to="/listings/new">
                  <Button size="compact">List an Animal</Button>
                </Link>
              }
            />
          )}

          {listingsStatus === "ready" && listings.length > 0 && (
            <div className="border-t border-line">
              {listings.map((l) => (
                <Link
                  key={l.id}
                  to={`/listings/${l.id}`}
                  className="flex flex-wrap items-center justify-between gap-2 border-b border-line py-3 hover:bg-paper-raised transition"
                >
                  <div>
                    <p className="text-ink">{l.title}</p>
                    <p className="text-xs text-ink/40">{l.animal_type} · {l.location}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    <StatusBadge status={l.status} />
                    <span className="font-mono text-ink">{formatCurrency(l.starting_price)}</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div>
          <h3 className="font-display text-xl text-ink mb-4">My Bids</h3>

          {bidsStatus === "error" && <ErrorState onRetry={loadBids} />}

          {bidsStatus === "ready" && bids.length === 0 && (
            <EmptyState
              title="You haven't placed any bids yet."
              description="Browse active auctions and place your first bid."
              action={
                <Link to="/" className="text-forest font-medium text-sm">
                  Browse Listings &rarr;
                </Link>
              }
            />
          )}

          {bidsStatus === "ready" && bids.length > 0 && (
            <div className="border-t border-line">
              {bids.map((b) => (
                <Link
                  key={b.id}
                  to={`/listings/${b.listing_id}`}
                  className="flex flex-wrap items-center justify-between gap-2 border-b border-line py-3 hover:bg-paper-raised transition"
                >
                  <div>
                    <p className="text-ink">{b.listing_title}</p>
                    <p className="text-xs text-ink/40 font-mono">{new Date(b.created_at).toLocaleString()}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    {b.is_winning && b.listing_status === "ACTIVE" && (
                      <span className="font-mono text-[11px] uppercase text-forest">Winning</span>
                    )}
                    <StatusBadge status={b.listing_status} />
                    <span className="font-mono text-ink">{formatCurrency(b.amount)}</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
