import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import client from "../api/client";
import { formatCurrency } from "../utils/formatCurrency";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import Badge from "../components/ui/Badge";
import { SkeletonBlock } from "../components/ui/Skeleton";
import ErrorState from "../components/ui/ErrorState";
import StarRating from "../components/domain/StarRating";
import { ListingRow } from "../components/domain/ListingCard";
import ReviewItem from "../components/domain/ReviewItem";
import { ReportButton } from "../components/domain/ListingActions";
import { useAuth } from "../context/AuthContext";
import { usePageTitle } from "../hooks/usePageTitle";

export default function UserProfile() {
  const { user } = useAuth();
  const { id } = useParams();
  const [profile, setProfile] = useState(null);
  const [listings, setListings] = useState([]);
  const [reviews, setReviews] = useState([]);
  const [status, setStatus] = useState("loading");

  usePageTitle(profile?.public_name);

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");

    Promise.all([
      client.get(`/auth/${id}/public-profile/`),
      client.get("/listings/", { params: { seller: id, status: "ACTIVE" } }),
      client.get(`/reviews/seller/${id}/`),
    ])
      .then(([profileRes, listingsRes, reviewsRes]) => {
        if (cancelled) return;
        setProfile(profileRes.data);
        setListings(listingsRes.data.results ?? listingsRes.data);
        setReviews(reviewsRes.data.results ?? reviewsRes.data);
        setStatus("ready");
      })
      .catch(() => {
        if (!cancelled) setStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, [id]);

  if (status === "loading") {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <main className="max-w-3xl mx-auto px-6 py-10 space-y-4">
          <SkeletonBlock className="h-32" />
          <SkeletonBlock className="h-48" />
        </main>
      </div>
    );
  }

  if (status === "error" || !profile) {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <main className="max-w-3xl mx-auto px-6 py-10">
          <ErrorState title="Couldn't load this profile." />
        </main>
      </div>
    );
  }

  const memberSince = new Date(profile.created_at).toLocaleDateString(undefined, {
    month: "long",
    year: "numeric",
  });
  const isVet = profile.role === "VET";
  const isVerified = isVet ? profile.pvmc_verified : profile.cnic_verified;

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <main className="max-w-3xl mx-auto px-6 py-10">
        <Link to="/" className="font-mono text-xs uppercase tracking-widest text-ink/50 hover:text-ink">
          &larr; Back
        </Link>

        <Panel className="mt-6 flex flex-col sm:flex-row gap-6 items-start">
          <div className="w-20 h-20 rounded-full bg-forest-light overflow-hidden shrink-0">
            {profile.profile_picture && (
              <img src={profile.profile_picture} alt={profile.public_name} className="w-full h-full object-cover" />
            )}
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h1 className="font-display text-2xl text-ink">{profile.public_name}</h1>
              {isVerified && <Badge variant="positive">Verified</Badge>}
              <Badge variant="neutral">{isVet ? "Veterinarian" : "Trader"}</Badge>
            </div>

            <p className="text-sm text-ink/50 mt-1">
              Member since {memberSince}
              {profile.location && ` · ${profile.location}`}
            </p>

            <div className="mt-2">
              {profile.rating_count > 0 ? (
                <StarRating rating={Number(profile.rating_average)} count={profile.rating_count} size="md" />
              ) : (
                <span className="text-sm text-ink/40">No reviews yet</span>
              )}
            </div>

            {isVet && (
              <div className="mt-3 text-sm text-ink/70 space-y-0.5">
                {profile.specialization && <p>Specialization: {profile.specialization}</p>}
                {profile.consultation_fee != null && (
                  <p>Consultation fee: {formatCurrency(profile.consultation_fee)}</p>
                )}
              </div>
            )}
          </div>
        </Panel>

        {listings.length > 0 && (
          <section className="mt-8">
            <h2 className="font-display text-lg text-ink mb-3">Active Listings</h2>
            <div className="divide-y divide-line border-t border-line">
              {listings.map((l) => (
                <ListingRow key={l.id} listing={l} />
              ))}
            </div>
          </section>
        )}

        {reviews.length > 0 && (
          <section className="mt-8">
            <h2 className="font-display text-lg text-ink mb-3">Reviews</h2>
            <div className="space-y-4">
              {reviews.map((r) => (
                <ReviewItem key={r.id} review={r} />
              ))}
            </div>
          </section>
        )}
        {user?.id !== profile.id && (
          <div className="mt-10 border-t border-line pt-4">
            <ReportButton userId={profile.id} label="Report or block this user" offerBlock />
          </div>
        )}
      </main>
    </div>
  );
}
