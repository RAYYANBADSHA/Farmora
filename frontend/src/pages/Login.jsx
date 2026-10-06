import { useState } from "react";
import { useNavigate, useSearchParams, useLocation, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { parseApiError } from "../utils/parseApiError";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import FormField from "../components/ui/FormField";
import Button from "../components/ui/Button";
import Alert from "../components/ui/Alert";
import SocialLoginButtons from "../components/domain/SocialLoginButtons";
import { usePageTitle } from "../hooks/usePageTitle";

export default function Login() {
  usePageTitle("Log in");
  const { login, verifyTwoFactor, verifyRegistrationOtp, resendRegistrationOtp } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  // Admin accounts get a second step: {challenge, otp_destination}. Google
  // sign-in hands it over through router state (see GoogleSignInButton).
  const [twoFactor, setTwoFactor] = useState(location.state?.twoFactor ?? null);
  const [code, setCode] = useState("");
  // An account whose signup code was never confirmed: {username, otp_destination}.
  const [unverified, setUnverified] = useState(null);
  const [resendNote, setResendNote] = useState(null);

  const finish = () => navigate(searchParams.get("next") || "/");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const challenge = await login(username, password);
      if (challenge) setTwoFactor(challenge);
      else finish();
    } catch (err) {
      const data = err?.response?.data;
      if (data?.code === "account_unverified") {
        setUnverified({ username: data.username, otp_destination: data.otp_destination });
        setCode("");
      } else {
        setError(parseApiError(err, "That email/username or password doesn't match our records."));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleSignupCode = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await verifyRegistrationOtp(unverified.username, code);
      finish();
    } catch (err) {
      setError(parseApiError(err, "That code is incorrect or has expired."));
    } finally {
      setSubmitting(false);
    }
  };

  const resendSignupCode = async () => {
    setError(null);
    setResendNote(null);
    try {
      const data = await resendRegistrationOtp(unverified.username);
      setResendNote(`New code sent to ${data.otp_destination}.`);
    } catch (err) {
      setError(parseApiError(err, "Couldn't send a new code — try again in a moment."));
    }
  };

  const handleCode = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await verifyTwoFactor(twoFactor.challenge, code);
      finish();
    } catch (err) {
      setError(parseApiError(err, "That code is incorrect or has expired."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="flex items-center justify-center px-4 py-20">
        {unverified ? (
          <form onSubmit={handleSignupCode} className="w-full max-w-sm">
            <Panel className="space-y-4">
              <h1 className="font-display text-2xl text-ink">Verify your account</h1>
              <p className="text-sm text-ink/60">
                Your account isn't verified yet. We sent a 6-digit code to{" "}
                <span className="font-mono">{unverified.otp_destination}</span>.
              </p>
              {error && <Alert variant="error">{error}</Alert>}
              {resendNote && <Alert variant="success">{resendNote}</Alert>}
              <FormField
                label="Verification code"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                inputMode="numeric"
                autoComplete="one-time-code"
                required
              />
              <Button type="submit" isLoading={submitting} className="w-full">
                Verify and log in
              </Button>
              <div className="flex justify-between text-sm">
                <button type="button" onClick={resendSignupCode} className="text-forest">
                  Send a new code
                </button>
                <button
                  type="button"
                  onClick={() => { setUnverified(null); setError(null); setResendNote(null); }}
                  className="text-ink/50 hover:text-ink"
                >
                  Back
                </button>
              </div>
            </Panel>
          </form>
        ) : twoFactor ? (
          <form onSubmit={handleCode} className="w-full max-w-sm">
            <Panel className="space-y-4">
              <h1 className="font-display text-2xl text-ink">Admin verification</h1>
              <p className="text-sm text-ink/60">
                We sent a 6-digit code to <span className="font-mono">{twoFactor.otp_destination}</span>.
              </p>
              {error && <Alert variant="error">{error}</Alert>}
              <FormField
                label="Login code"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                inputMode="numeric"
                autoComplete="one-time-code"
                required
              />
              <Button type="submit" isLoading={submitting} className="w-full">
                Verify
              </Button>
              <button
                type="button"
                onClick={() => { setTwoFactor(null); setCode(""); setError(null); }}
                className="text-sm text-ink/50 hover:text-ink w-full text-center"
              >
                Start over
              </button>
            </Panel>
          </form>
        ) : (
          <form onSubmit={handleSubmit} className="w-full max-w-sm">
            <Panel className="space-y-4">
              <h1 className="font-display text-2xl text-ink">Welcome back</h1>
              {error && <Alert variant="error">{error}</Alert>}
              <SocialLoginButtons />
              <FormField label="Email or username" value={username} onChange={(e) => setUsername(e.target.value)} required autoComplete="username" />
              <FormField label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
              <div className="text-end -mt-2">
                <Link to="/forgot-password" className="text-xs text-ink/60 hover:text-ink underline">
                  Forgot password?
                </Link>
              </div>
              <Button type="submit" isLoading={submitting} className="w-full">
                Log In
              </Button>
              <p className="text-xs text-ink/40 text-center">
                By continuing, you agree to Farmora's{" "}
                <Link to="/terms" className="underline hover:text-ink">Terms of Service</Link> and{" "}
                <Link to="/privacy" className="underline hover:text-ink">Privacy Policy</Link>.
              </p>
              <p className="text-sm text-ink/50 text-center">
                New to Farmora? <Link to="/register" className="text-forest font-medium">Create an account</Link>
              </p>
            </Panel>
          </form>
        )}
      </div>
    </div>
  );
}
