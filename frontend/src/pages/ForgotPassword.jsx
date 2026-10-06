import { useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import { parseApiError } from "../utils/parseApiError";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import FormField from "../components/ui/FormField";
import Button from "../components/ui/Button";
import Alert from "../components/ui/Alert";
import { usePageTitle } from "../hooks/usePageTitle";

export default function ForgotPassword() {
  usePageTitle("Reset password");
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await client.post("/auth/password/forgot/", { email });
      setSent(true);
    } catch (err) {
      setError(parseApiError(err, "Couldn't send the reset email — please try again."));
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
            <h1 className="font-display text-2xl text-ink">Reset your password</h1>
            {sent ? (
              <Alert variant="success">
                If {email} has a Farmora account, we've emailed a link to reset the password. Check your inbox and spam folder.
              </Alert>
            ) : (
              <>
                <p className="text-sm text-ink/60">Enter your account's email and we'll send you a reset link.</p>
                {error && <Alert variant="error">{error}</Alert>}
                <FormField label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
                <Button type="submit" isLoading={submitting} className="w-full">
                  Send reset link
                </Button>
              </>
            )}
            <p className="text-sm text-ink/50 text-center">
              <Link to="/login" className="text-forest font-medium">Back to log in</Link>
            </p>
          </Panel>
        </form>
      </div>
    </div>
  );
}
