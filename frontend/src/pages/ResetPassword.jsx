import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import client from "../api/client";
import { parseApiError } from "../utils/parseApiError";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import FormField from "../components/ui/FormField";
import Button from "../components/ui/Button";
import Alert from "../components/ui/Alert";
import { usePageTitle } from "../hooks/usePageTitle";

/** Landing page for the emailed reset link: /reset-password?uid=…&token=… */
export default function ResetPassword() {
  usePageTitle("Choose a new password");
  const [searchParams] = useSearchParams();
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await client.post("/auth/password/reset/", {
        uid: searchParams.get("uid"),
        token: searchParams.get("token"),
        password,
        password_confirm: passwordConfirm,
      });
      setDone(true);
    } catch (err) {
      setError(parseApiError(err, "Couldn't reset the password — the link may have expired."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="flex items-center justify-center px-4 py-20">
        <form onSubmit={handleSubmit} className="w-full max-w-sm">
          <Panel className="space-y-4">
            <h1 className="font-display text-2xl text-ink">Choose a new password</h1>
            {done ? (
              <>
                <Alert variant="success">Password updated. Every other device has been logged out.</Alert>
                <Link to="/login">
                  <Button className="w-full">Log in</Button>
                </Link>
              </>
            ) : (
              <>
                {error && <Alert variant="error">{error}</Alert>}
                <FormField label="New password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="new-password" hint="At least 8 characters, not all numbers." />
                <FormField label="Confirm new password" type="password" value={passwordConfirm} onChange={(e) => setPasswordConfirm(e.target.value)} required autoComplete="new-password" />
                <Button type="submit" isLoading={submitting} className="w-full">
                  Update password
                </Button>
                <p className="text-sm text-ink/50 text-center">
                  Link expired? <Link to="/forgot-password" className="text-forest font-medium">Request a new one</Link>
                </p>
              </>
            )}
          </Panel>
        </form>
      </div>
    </div>
  );
}
