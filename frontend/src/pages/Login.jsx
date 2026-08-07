import { useState } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { parseApiError } from "../utils/parseApiError";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import FormField from "../components/ui/FormField";
import Button from "../components/ui/Button";
import Alert from "../components/ui/Alert";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username, password);
      navigate(searchParams.get("next") || "/");
    } catch (err) {
      setError(parseApiError(err, "That username or password doesn't match our records."));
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
            <h1 className="font-display text-2xl text-ink">Welcome back</h1>
            {error && <Alert variant="error">{error}</Alert>}
            <FormField label="Username" value={username} onChange={(e) => setUsername(e.target.value)} required autoComplete="username" />
            <FormField label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
            <Button type="submit" isLoading={submitting} className="w-full">
              Log In
            </Button>
            <p className="text-sm text-ink/50 text-center">
              New to Farmora? <Link to="/register" className="text-forest font-medium">Create an account</Link>
            </p>
          </Panel>
        </form>
      </div>
    </div>
  );
}
