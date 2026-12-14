/**
 * "Continue with Google" above the email/password form.
 *
 * Google sign-in is fully wired up (see GoogleSignInButton); it only needs
 * a Google OAuth client ID (backend/.env GOOGLE_CLIENT_ID and frontend/.env
 * VITE_GOOGLE_CLIENT_ID, the same value). Until one is set, nothing is
 * shown here at all, so the login page never carries a half-finished
 * button.
 */
import GoogleSignInButton from "./GoogleSignInButton";

const GOOGLE_CONFIGURED = Boolean(import.meta.env.VITE_GOOGLE_CLIENT_ID);

export default function SocialLoginButtons() {
  if (!GOOGLE_CONFIGURED) return null;

  return (
    <div className="space-y-2">
      <GoogleSignInButton />

      <div className="flex items-center gap-3 py-1">
        <div className="flex-1 h-px bg-line" />
        <span className="text-xs text-ink/40 font-mono uppercase tracking-wide">or continue with email</span>
        <div className="flex-1 h-px bg-line" />
      </div>
    </div>
  );
}
