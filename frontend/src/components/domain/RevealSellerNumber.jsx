import { useState } from "react";
import { useNavigate } from "react-router-dom";
import client from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { parseApiError } from "../../utils/parseApiError";

const SAFETY_TIPS = [
  "Never send money in advance — inspect the animal in person first.",
  "Meet in a safe, public location whenever possible.",
  "Don't share your CNIC, OTPs, or banking details over the phone.",
  "Report suspicious sellers so we can look into them.",
];

/**
 * Replaces the old "watch"/heart button on the listing detail page. The
 * seller's number is never included in the listing payload itself (see
 * RevealSellerPhoneView) — it's fetched only after the buyer clicks through
 * this agreement, mirroring the "Show Number" + safety-tips pattern used by
 * PakWheels and similar marketplaces.
 */
export default function RevealSellerNumber({ listingId }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [phase, setPhase] = useState("hidden"); // hidden | confirming | loading | revealed | error
  const [phoneNumber, setPhoneNumber] = useState(null);
  const [error, setError] = useState(null);

  const start = () => {
    // Same gate as "Contact Seller" — this endpoint requires auth anyway,
    // so send a logged-out visitor straight to login (with a way back to
    // this exact listing) instead of showing the agreement modal only to
    // have the actual reveal fail right after.
    if (!user) {
      navigate(`/login?next=/listings/${listingId}`);
      return;
    }
    setPhase("confirming");
  };

  const reveal = async () => {
    setPhase("loading");
    try {
      const { data } = await client.post(`/listings/${listingId}/reveal-phone/`);
      setPhoneNumber(data.phone_number);
      setPhase("revealed");
    } catch (err) {
      setError(parseApiError(err, "Couldn't load the seller's number."));
      setPhase("error");
    }
  };

  return (
    <>
      {phase === "hidden" && (
        <button
          type="button"
          onClick={start}
          className="w-full border border-ink px-4 py-2 text-sm font-medium hover:bg-forest-light transition"
        >
          Show Seller's Number
        </button>
      )}

      {phase === "loading" && (
        <button type="button" disabled className="w-full border border-line px-4 py-2 text-sm text-ink/40">
          Loading…
        </button>
      )}

      {phase === "revealed" && phoneNumber && (
        <div className="w-full text-center bg-forest-light border border-line px-4 py-2">
          <p className="font-mono text-sm text-ink tracking-wide">{phoneNumber}</p>
        </div>
      )}

      {phase === "error" && (
        <div className="text-center">
          <p className="text-sm text-clay">{error}</p>
          <button type="button" onClick={() => setPhase("hidden")} className="text-xs text-ink/50 underline mt-1">
            Try again
          </button>
        </div>
      )}

      {phase === "confirming" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 px-4">
          <div className="bg-paper border border-line max-w-sm w-full p-6 relative">
            <button
              type="button"
              aria-label="Close"
              onClick={() => setPhase("hidden")}
              className="absolute top-3 end-3 text-ink/40 hover:text-ink text-lg leading-none"
            >
              &times;
            </button>
            <h3 className="font-display text-lg text-ink text-center mb-1">Tips for a Safe Deal</h3>
            <p className="text-xs text-ink/50 text-center mb-4">Please review before contacting the seller.</p>
            <ul className="space-y-3">
              {SAFETY_TIPS.map((tip) => (
                <li key={tip} className="flex items-start gap-3 text-sm text-ink/80">
                  <span className="mt-1.5 w-1.5 h-1.5 bg-clay shrink-0" />
                  {tip}
                </li>
              ))}
            </ul>
            <button
              type="button"
              onClick={reveal}
              className="mt-6 w-full bg-ink text-paper py-2.5 text-sm font-medium hover:bg-forest transition"
            >
              I Understand, Continue
            </button>
          </div>
        </div>
      )}
    </>
  );
}
