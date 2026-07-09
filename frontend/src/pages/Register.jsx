import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const ROLES = [
  { value: "BUYER", label: "Buyer" },
  { value: "SELLER", label: "Seller / Farmer" },
  { value: "VET", label: "Veterinarian" },
];

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    username: "", email: "", password: "", password_confirm: "",
    role: "BUYER", phone_number: "", location: "",
    cnic_number: "", pvmc_license_number: "",
  });
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await register(form);
      navigate("/");
    } catch (err) {
      const data = err.response?.data;
      setError(data ? Object.values(data).flat().join(" ") : "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-farmora-cream px-4">
      <form onSubmit={handleSubmit} className="w-full max-w-md bg-white rounded-2xl shadow-md p-8 space-y-4">
        <h1 className="text-2xl font-semibold text-farmora-green">Create your Farmora account</h1>

        {error && <p className="text-red-600 text-sm">{error}</p>}

        <div className="grid grid-cols-3 gap-2">
          {ROLES.map((r) => (
            <button
              type="button"
              key={r.value}
              onClick={() => setForm({ ...form, role: r.value })}
              className={`py-2 rounded-lg text-sm border transition ${
                form.role === r.value
                  ? "bg-farmora-green text-white border-farmora-green"
                  : "border-gray-300 text-gray-600"
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>

        <input name="username" placeholder="Username" value={form.username} onChange={handleChange} required
          className="w-full border rounded-lg px-3 py-2" />
        <input name="email" type="email" placeholder="Email" value={form.email} onChange={handleChange} required
          className="w-full border rounded-lg px-3 py-2" />
        <input name="phone_number" placeholder="Phone Number (03XXXXXXXXX)" value={form.phone_number} onChange={handleChange}
          className="w-full border rounded-lg px-3 py-2" />
        <input name="location" placeholder="City / Location" value={form.location} onChange={handleChange}
          className="w-full border rounded-lg px-3 py-2" />

        {form.role === "SELLER" && (
          <input name="cnic_number" placeholder="CNIC Number (XXXXX-XXXXXXX-X)" value={form.cnic_number} onChange={handleChange} required
            className="w-full border rounded-lg px-3 py-2" />
        )}
        {form.role === "VET" && (
          <input name="pvmc_license_number" placeholder="PVMC License Number" value={form.pvmc_license_number} onChange={handleChange} required
            className="w-full border rounded-lg px-3 py-2" />
        )}

        <input name="password" type="password" placeholder="Password" value={form.password} onChange={handleChange} required
          className="w-full border rounded-lg px-3 py-2" />
        <input name="password_confirm" type="password" placeholder="Confirm Password" value={form.password_confirm} onChange={handleChange} required
          className="w-full border rounded-lg px-3 py-2" />

        <button type="submit" disabled={submitting}
          className="w-full bg-farmora-green text-white py-2 rounded-lg font-medium disabled:opacity-50">
          {submitting ? "Creating account..." : "Sign Up"}
        </button>

        <p className="text-sm text-gray-500 text-center">
          Already have an account? <Link to="/login" className="text-farmora-green font-medium">Log in</Link>
        </p>
      </form>
    </div>
  );
}
