import { useEffect, useState } from "react";
import client from "../../api/client";
import { formatCurrency } from "../../utils/formatCurrency";
import { parseApiError } from "../../utils/parseApiError";
import { goToCheckout } from "../../utils/checkout";
import Button from "../ui/Button";

/**
 * Owner-only upsell on the listing detail page — pick a featured tier and
 * pay for it through the gateway. Prices come from the backend's tier
 * table, never hardcoded here. Buying again while already featured
 * extends the current window rather than replacing it (see
 * payments/services.py, _fulfil_featured).
 */
export default function PromoteListing({ listing }) {
  const [tiers, setTiers] = useState([]);
  const [pendingTier, setPendingTier] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    client
      .get("/payments/featured/tiers/")
      .then(({ data }) => setTiers(data))
      .catch(() => setError("Couldn't load promotion options right now."));
  }, []);

  const buy = async (tier) => {
    setError("");
    setPendingTier(tier);
    try {
      const { data } = await client.post("/payments/featured/checkout/", { listing: listing.id, tier });
      goToCheckout(data.checkout);
    } catch (err) {
      setError(parseApiError(err, "Couldn't start the payment — please try again."));
      setPendingTier(null);
    }
  };

  return (
    <div className="border border-line bg-paper-raised p-5 mt-6">
      <p className="font-mono text-xs uppercase tracking-widest text-gold-dark">Promote this listing</p>
      {listing.is_featured ? (
        <p className="text-sm text-ink/70 mt-1">
          Featured until {new Date(listing.featured_until).toLocaleDateString()}. Buying again extends it.
        </p>
      ) : (
        <p className="text-sm text-ink/70 mt-1">
          Featured listings are shown first on the homepage and carry a Featured badge.
        </p>
      )}

      <div className="mt-4 grid sm:grid-cols-3 gap-3">
        {tiers.map((t) => (
          <div key={t.tier} className="border border-line p-3 flex flex-col">
            <p className="text-sm font-medium text-ink">{t.label}</p>
            <p className="font-mono text-lg text-ink mt-1">{formatCurrency(t.price)}</p>
            <Button
              size="compact"
              className="mt-3"
              isLoading={pendingTier === t.tier}
              disabled={pendingTier !== null}
              onClick={() => buy(t.tier)}
            >
              Pay & Promote
            </Button>
          </div>
        ))}
      </div>

      {error && <p className="text-xs text-clay mt-3">{error}</p>}
    </div>
  );
}
