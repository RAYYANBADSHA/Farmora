import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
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
      navigate("/");
    } catch {
      setError("Invalid username or password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-farmora-cream px-4">
      <form onSubmit={handleSubmit} className="w-full max-w-sm bg-white rounded-2xl shadow-md p-8 space-y-4">
        <h1 className="text-2xl font-semibold text-farmora-green">Welcome back</h1>
        {error && <p className="text-red-600 text-sm">{error}</p>}
        <input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Username" required
          className="w-full border rounded-lg px-3 py-2" />
        <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" placeholder="Password" required
          className="w-full border rounded-lg px-3 py-2" />
        <button type="submit" disabled={submitting}
          className="w-full bg-farmora-green text-white py-2 rounded-lg font-medium disabled:opacity-50">
          {submitting ? "Logging in..." : "Log In"}
        </button>
        <p className="text-sm text-gray-500 text-center">
          New to Farmora? <Link to="/register" className="text-farmora-green font-medium">Create an account</Link>
        </p>
      </form>
    </div>
  );
}
