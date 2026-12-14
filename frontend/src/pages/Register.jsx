import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { parseApiError, parseFieldErrors } from "../utils/parseApiError";
import { checkPassword, checkPersonName, collectErrors } from "../utils/validators";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import FormField from "../components/ui/FormField";
import Button from "../components/ui/Button";
import Alert from "../components/ui/Alert";
import { usePageTitle } from "../hooks/usePageTitle";

export default function Register() {
  usePageTitle("Create an account");
  const { register, verifyRegistrationOtp, resendRegistrationOtp } = useAuth();
  const navigate = useNavigate();
  // Deliberately just the essentials — phone number, location, and
  // becoming a vet are all things to fill in later from the profile page,
  // not a wall of fields blocking signup. Role defaults to TRADER on the
  // backend; there's no picker here anymore.
  const [form, setForm] = useState({
    email: "", full_name: "", password: "", password_confirm: "",
  });
  const [error, setError] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  // Once registration succeeds, this holds {username, otp_channel,
  // otp_destination} and the form below switches to code entry — the
  // account isn't usable (can't log in) until the code is confirmed.
  const [pendingVerification, setPendingVerification] = useState(null);
  const [code, setCode] = useState("");
  const [verifying, setVerifying] = useState(false);
  const [resending, setResending] = useState(false);
  const [resendMessage, setResendMessage] = useState(null);

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setFieldErrors((prev) => ({ ...prev, [e.target.name]: null }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    const problems = collectErrors({
      full_name: () => checkPersonName(form.full_name),
      password: () => checkPassword(form.password),
      password_confirm: () => (form.password !== form.password_confirm ? "Passwords don't match." : null),
    });
    setFieldErrors(problems);
    if (Object.keys(problems).length) return;

    setSubmitting(true);
    try {
      const data = await register(form);
      setPendingVerification(data);
    } catch (err) {
      const { fields, general } = parseFieldErrors(
        err,
        ["email", "full_name", "password", "password_confirm"],
        "Registration didn't go through. Check your details and try again.",
      );
      setFieldErrors(fields);
      setError(general);
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerify = async (e) => {
    e.preventDefault();
    setError(null);
    setVerifying(true);
    try {
      await verifyRegistrationOtp(pendingVerification.username, code);
      navigate("/");
    } catch (err) {
      setError(parseApiError(err, "That code didn't work. Check it and try again."));
    } finally {
      setVerifying(false);
    }
  };

  const handleResend = async () => {
    setError(null);
    setResendMessage(null);
    setResending(true);
    try {
      const data = await resendRegistrationOtp(pendingVerification.username);
      setPendingVerification(data.otp_destination ? { ...pendingVerification, ...data } : pendingVerification);
      setResendMessage("A new code is on its way.");
    } catch (err) {
      setError(parseApiError(err, "Couldn't send a new code right now."));
    } finally {
      setResending(false);
    }
  };

  if (pendingVerification) {
    const channelLabel = pendingVerification.otp_channel === "phone" ? "phone" : "email";
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <div className="flex items-center justify-center px-4 py-16">
          <form onSubmit={handleVerify} className="w-full max-w-md">
            <Panel className="space-y-4">
              <h1 className="font-display text-2xl text-ink">Verify your {channelLabel}</h1>
              <p className="text-sm text-ink/60">
                We sent a 6-digit code to <span className="font-medium text-ink">{pendingVerification.otp_destination}</span>.
                Enter it below to finish creating your account.
              </p>
              {error && <Alert variant="error">{error}</Alert>}
              {resendMessage && <Alert variant="success">{resendMessage}</Alert>}

              <FormField
                label="Verification Code"
                name="code"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                required
                autoFocus
                inputMode="numeric"
                hint="6 digits"
              />

              <Button type="submit" isLoading={verifying} className="w-full" disabled={code.length !== 6}>
                Verify & Continue
              </Button>

              <button
                type="button"
                onClick={handleResend}
                disabled={resending}
                className="text-sm text-forest font-medium w-full text-center disabled:opacity-50"
              >
                {resending ? "Sending…" : "Didn't get it? Resend code"}
              </button>
            </Panel>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="flex items-center justify-center px-4 py-16">
        <form onSubmit={handleSubmit} className="w-full max-w-md">
          <Panel className="space-y-4">
            <h1 className="font-display text-2xl text-ink">Create your account</h1>
            {error && <Alert variant="error">{error}</Alert>}

            <FormField label="Email Address" name="email" type="email" value={form.email} onChange={handleChange} required autoComplete="email" maxLength={254} error={fieldErrors.email} />
            <FormField label="Full Name" name="full_name" value={form.full_name} onChange={handleChange} required autoComplete="name" maxLength={150} error={fieldErrors.full_name} />
            <FormField
              label="Password"
              name="password"
              type="password"
              value={form.password}
              onChange={handleChange}
              required
              minLength={8}
              autoComplete="new-password"
              error={fieldErrors.password}
              hint="At least 8 characters, not only numbers, and not a common password."
            />
            <FormField
              label="Confirm Password"
              name="password_confirm"
              type="password"
              value={form.password_confirm}
              onChange={handleChange}
              required
              autoComplete="new-password"
              error={fieldErrors.password_confirm || (form.password_confirm && form.password !== form.password_confirm ? "Passwords don't match" : null)}
            />

            <label className="flex items-center gap-2 text-sm text-ink/70">
              <input type="checkbox" defaultChecked className="accent-forest" />
              Send me updates and relevant news.
            </label>

            <Button type="submit" isLoading={submitting} className="w-full">
              Sign Up
            </Button>

            <p className="text-sm text-ink/50 text-center">
              Already have an account? <Link to="/login" className="text-forest font-medium">Log in</Link>
            </p>

            <p className="text-xs text-ink/40 text-center">
              By continuing, you agree to Farmora's{" "}
              <Link to="/terms" className="underline hover:text-ink">Terms of Service</Link> and{" "}
              <Link to="/privacy" className="underline hover:text-ink">Privacy Policy</Link>.
            </p>
          </Panel>
        </form>
      </div>
    </div>
  );
}
