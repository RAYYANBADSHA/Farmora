import { Link } from "react-router-dom";
import { formatCurrency } from "../../utils/formatCurrency";
import HealthBadge from "./HealthBadge";
import CountdownTimer from "./CountdownTimer";
import { useI18n } from "../../i18n/context";
import StarRating from "./StarRating";

/** Shown on listings with a live paid promotion (payments.FeaturedPlacement). */
export function FeaturedBadge() {
  const { t } = useI18n();
  return (
    <span className="inline-block font-mono text-[11px] uppercase tracking-wide px-2 py-1 rounded-full bg-gold text-paper">
      {t("card.featured")}
    </span>
  );
}

/**
 * The compact ledger-row listing pattern — dense, text-forward, used
 * wherever many rows need to be scanned fast (seller's own listings,
 * admin review queue, other internal dashboard contexts). Unlike the
 * public browse card below, this internal context still benefits from
 * the extra detail (health, rating) since it's the seller/admin working
 * through their own listings, not a buyer browsing.
 */
export function ListingRow({ listing }) {
  return (
    <Link
      to={`/listings/${listing.id}`}
      className="grid grid-cols-[80px_1fr_auto] sm:grid-cols-[96px_2fr_1fr_auto] gap-4 items-center border-b border-line py-4 hover:bg-paper-raised transition"
    >
      <div className="w-20 h-16 sm:w-24 sm:h-20 bg-forest-light overflow-hidden">
        {listing.primary_image && (
          <img src={listing.primary_image} alt={listing.title} className="w-full h-full object-cover" />
        )}
      </div>
      <div>
        <p className="font-display text-lg text-ink">{listing.title}</p>
        <p className="text-sm text-ink/50">
          {listing.breed || listing.animal_type} · {listing.location}
        </p>
      </div>
      <div className="hidden sm:block">
        <HealthBadge status={listing.health_status} />
        {listing.seller_rating_count > 0 && (
          <p className="mt-1">
            <StarRating rating={Number(listing.seller_rating)} count={listing.seller_rating_count} />
            <span className="block text-xs text-ink/40">{listing.seller_trust_level}</span>
          </p>
        )}
      </div>
      <div className="text-end">
        <p className="font-mono text-lg text-ink">{formatCurrency(listing.starting_price)}</p>
        {listing.listing_mode === "AUCTION" && listing.auction_deadline && (
          <p className="text-[11px] mt-0.5">
            <CountdownTimer deadline={listing.auction_deadline} endedLabel="Ended" />
          </p>
        )}
        {listing.listing_mode === "AUCTION" && (
          <p className="font-mono text-[10px] uppercase tracking-widest text-gold-dark">starting bid</p>
        )}
      </div>
    </Link>
  );
}

/**
 * Photo-forward card — used on the public browse grid. Deliberately pared
 * down to just what a buyer needs to decide whether to open a listing at
 * all: photo, name, price, location. Everything else (health status,
 * seller rating/verification, price-range estimate, auction countdown) now
 * lives on the listing detail page instead, in full, once they've actually
 * clicked in — keeps the grid clean and fast to scan rather than cluttered
 * with badges competing for attention.
 */
export function ListingPhotoCard({ listing }) {
  const { t } = useI18n();
  return (
    <Link
      to={`/listings/${listing.id}`}
      className="group block border border-line bg-paper-raised hover:border-ink transition"
    >
      <div className="aspect-[4/3] bg-forest-light overflow-hidden relative">
        {listing.primary_image ? (
          <img
            src={listing.primary_image}
            alt={listing.title}
            loading="lazy"
            decoding="async"
            className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-200"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-ink/30 font-mono text-xs uppercase tracking-widest">
            {t("card.noPhoto")}
          </div>
        )}
        <div className="absolute top-2 start-2 flex flex-wrap gap-1">
          {listing.is_featured && <FeaturedBadge />}
          <HealthBadge status={listing.health_status} />
        </div>
      </div>

      <div className="p-3 sm:p-4">
        <p className="font-display text-lg text-ink leading-snug truncate">{listing.title}</p>
        <p className="text-sm text-ink/50 mt-0.5 truncate">
          {[listing.city, listing.location].filter(Boolean).join(" · ")}
        </p>
        {listing.listing_mode === "AUCTION" ? (
          <div className="mt-2">
            <p className="font-mono text-[10px] uppercase tracking-widest text-ink/40">
              {listing.current_bid ? t("card.currentBid") : t("card.startingBid")}
            </p>
            <p className="font-mono text-base sm:text-lg text-ink whitespace-nowrap">{formatCurrency(listing.current_bid ?? listing.starting_price)}</p>
            {listing.auction_deadline && (
              <p className="text-[11px] mt-0.5">
                <CountdownTimer deadline={listing.auction_deadline} endedLabel="Ended" />
              </p>
            )}
          </div>
        ) : (
          <p className="font-mono text-base sm:text-lg text-ink mt-2 whitespace-nowrap">{formatCurrency(listing.starting_price)}</p>
        )}
      </div>
    </Link>
  );
}

// Default export keeps existing imports (`import ListingCard from ...`) working —
// it now points at the photo-forward card, since that's the public browse context
// this component is used in on Home.jsx. Internal/dashboard contexts that want the
// dense row should import { ListingRow } explicitly.
export default ListingPhotoCard;
