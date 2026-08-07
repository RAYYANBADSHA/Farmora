import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { parseApiError } from "../utils/parseApiError";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import FormField from "../components/ui/FormField";
import Button from "../components/ui/Button";
import Alert from "../components/ui/Alert";

const ROLES = [
  { value: "TRADER", label: "Trader (Buy & Sell)" },
  { value: "VET", label: "Veterinarian" },
];

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    username: "", email: "", password: "", password_confirm: "",
    role: "TRADER", phone_number: "", location: "",
    pvmc_license_number: "",
  });
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    if (form.password !== form.password_confirm) {
      setError("Passwords don't match — check both fields.");
      return;
    }

    setSubmitting(true);
    try {
      await register(form);
      navigate("/");
    } catch (err) {
      setError(parseApiError(err, "Registration didn't go through. Check your details and try again."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="flex items-center justify-center px-4 py-16">
        <form onSubmit={handleSubmit} className="w-full max-w-md">
          <Panel className="space-y-4">
            <h1 className="font-display text-2xl text-ink">Create your account</h1>
            {error && <Alert variant="error">{error}</Alert>}

            <div>
              <label className="block text-xs font-mono uppercase tracking-wide text-ink/60 mb-1">I am a</label>
              <div className="grid grid-cols-2 gap-2">
                {ROLES.map((r) => (
                  <button
                    type="button"
                    key={r.value}
                    onClick={() => setForm({ ...form, role: r.value })}
                    className={`py-2 text-sm border transition ${
                      form.role === r.value ? "bg-ink text-paper border-ink" : "border-line text-ink/60 hover:border-ink/40"
                    }`}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
              {form.role === "TRADER" && (
                <p className="text-xs text-ink/40 mt-1.5">
                  You can browse, list, and bid right away. Add your CNIC from your profile any time to earn the Verified badge.
                </p>
              )}
            </div>

            <FormField label="Username" name="username" value={form.username} onChange={handleChange} required autoComplete="username" />
            <FormField label="Email" name="email" type="email" value={form.email} onChange={handleChange} required autoComplete="email" />
            <FormField
              label="Phone Number"
              name="phone_number"
              value={form.phone_number}
              onChange={handleChange}
              hint="Format: 03XXXXXXXXX"
            />
            <FormField label="City / Location" name="location" value={form.location} onChange={handleChange} />

            {form.role === "VET" && (
              <FormField
                label="PVMC License Number"
                name="pvmc_license_number"
                value={form.pvmc_license_number}
                onChange={handleChange}
                required
              />
            )}

            <FormField label="Password" name="password" type="password" value={form.password} onChange={handleChange} required autoComplete="new-password" />
            <FormField
              label="Confirm Password"
              name="password_confirm"
              type="password"
              value={form.password_confirm}
              onChange={handleChange}
              required
              autoComplete="new-password"
              error={form.password_confirm && form.password !== form.password_confirm ? "Passwords don't match" : null}
            />

            <Button type="submit" isLoading={submitting} className="w-full">
              Sign Up
            </Button>

            <p className="text-sm text-ink/50 text-center">
              Already have an account? <Link to="/login" className="text-forest font-medium">Log in</Link>
            </p>
          </Panel>
        </form>
      </div>
    </div>
  );
}
