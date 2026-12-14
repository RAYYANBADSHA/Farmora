import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { parseApiError } from "../../utils/parseApiError";

// A public OAuth client ID (safe to ship in frontend code — see
// backend/config/settings.py GOOGLE_CLIENT_ID for setup instructions).
// SocialLoginButtons only renders this once the ID is set; the disabled
// fallback below is a safety net if it's ever rendered without one.
const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;
const SCRIPT_ID = "google-identity-services";

function loadGoogleScript() {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) {
      resolve();
      return;
    }
    const existing = document.getElementById(SCRIPT_ID);
    if (existing) {
      existing.addEventListener("load", () => resolve());
      existing.addEventListener("error", () => reject(new Error("Failed to load Google sign-in.")));
      return;
    }
    const script = document.createElement("script");
    script.id = SCRIPT_ID;
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Failed to load Google sign-in."));
    document.head.appendChild(script);
  });
}

export default function GoogleSignInButton() {
  const { loginWithGoogleCredential } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const buttonRef = useRef(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!CLIENT_ID || !buttonRef.current) return undefined;

    let cancelled = false;

    loadGoogleScript()
      .then(() => {
        if (cancelled || !buttonRef.current) return;
        window.google.accounts.id.initialize({
          client_id: CLIENT_ID,
          callback: async (response) => {
            setError(null);
            try {
              const challenge = await loginWithGoogleCredential(response.credential);
              if (challenge) {
                // Admin account — finish on the login page's code step.
                navigate(`/login?${searchParams}`, { state: { twoFactor: challenge } });
              } else {
                navigate(searchParams.get("next") || "/");
              }
            } catch (err) {
              setError(parseApiError(err, "Google sign-in didn't work. Try again."));
            }
          },
        });
        window.google.accounts.id.renderButton(buttonRef.current, {
          theme: "outline",
          size: "large",
          width: 320,
        });
      })
      .catch(() => setError("Couldn't load Google sign-in."));

    return () => {
      cancelled = true;
    };
  }, [loginWithGoogleCredential, navigate, searchParams]);

  if (!CLIENT_ID) {
    return (
      <button
        type="button"
        disabled
        title="Needs a Google OAuth client ID to go live — see backend/.env GOOGLE_CLIENT_ID"
        className="w-full flex items-center justify-center gap-2 border border-line bg-paper px-4 py-2 text-sm text-ink/40 cursor-not-allowed"
      >
        <GoogleGlyph />
        Continue with Google
        <span className="text-[10px] uppercase tracking-wide ms-1">(not set up yet)</span>
      </button>
    );
  }

  return (
    <div>
      <div ref={buttonRef} className="w-full flex justify-center [&>div]:w-full" />
      {error && <p className="text-xs text-clay mt-1">{error}</p>}
    </div>
  );
}

function GoogleGlyph() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24">
      <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
      <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
      <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" />
      <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" />
    </svg>
  );
}
