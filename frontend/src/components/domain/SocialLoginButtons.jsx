/**
 * Google sign-in is fully wired up (see GoogleSignInButton) — it just
 * needs a real OAuth client ID configured to go live (backend/.env
 * GOOGLE_CLIENT_ID + frontend/.env VITE_GOOGLE_CLIENT_ID). Facebook still
 * needs a Facebook App ID and isn't wired up yet, so it stays shown
 * disabled with a clear label — same honesty rule this app already
 * follows for the video-call stub in vet/video.py: never pretend a stub
 * works.
 */
import GoogleSignInButton from "./GoogleSignInButton";

export default function SocialLoginButtons() {
  return (
    <div className="space-y-2">
      <GoogleSignInButton />

      <button
        type="button"
        disabled
        title="Needs a Facebook App ID to go live"
        className="w-full flex items-center justify-center gap-2 border border-line bg-paper px-4 py-2 text-sm text-ink/40 cursor-not-allowed"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="#1877F2">
          <path d="M24 12.07C24 5.4 18.63 0 12 0S0 5.4 0 12.07C0 18.1 4.39 23.1 10.13 24v-8.44H7.08v-3.49h3.05V9.41c0-3.02 1.79-4.69 4.53-4.69 1.31 0 2.68.24 2.68.24v2.97h-1.51c-1.49 0-1.95.93-1.95 1.89v2.25h3.32l-.53 3.49h-2.79V24C19.61 23.1 24 18.1 24 12.07z" />
        </svg>
        Continue with Facebook
        <span className="text-[10px] uppercase tracking-wide ms-1">(coming soon)</span>
      </button>

      <div className="flex items-center gap-3 py-1">
        <div className="flex-1 h-px bg-line" />
        <span className="text-xs text-ink/40 font-mono uppercase tracking-wide">or continue with email</span>
        <div className="flex-1 h-px bg-line" />
      </div>
    </div>
  );
}
