import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import client from "../api/client";
import { parseApiError } from "../utils/parseApiError";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import Alert from "../components/ui/Alert";
import { usePageTitle } from "../hooks/usePageTitle";

/** Landing page for the unsubscribe link in notification emails — works without logging in. */
export default function Unsubscribe() {
  usePageTitle("Email preferences");
  const [searchParams] = useSearchParams();
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    client
      .post("/notifications/unsubscribe/", { token: searchParams.get("token") })
      .then(({ data }) => setResult(data.detail))
      .catch((err) => setError(parseApiError(err, "This unsubscribe link isn't valid.")));
  }, [searchParams]);

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="flex items-center justify-center px-4 py-20">
        <Panel className="w-full max-w-sm space-y-4">
          <h1 className="font-display text-2xl text-ink">Email preferences</h1>
          {!result && !error && <p className="text-sm text-ink/50">Updating…</p>}
          {result && <Alert variant="success">{result}</Alert>}
          {error && <Alert variant="error">{error}</Alert>}
          <p className="text-sm text-ink/60">
            You can change all email settings from your{" "}
            <Link to="/profile" className="underline">profile</Link>.
          </p>
        </Panel>
      </div>
    </div>
  );
}
