import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import client from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { parseApiError } from "../../utils/parseApiError";
import Panel from "../ui/Panel";
import FormField from "../ui/FormField";
import Button from "../ui/Button";
import Alert from "../ui/Alert";

/** Change password — or set one, for accounts created through Google. */
export function ChangePasswordPanel({ hasPassword }) {
  const { replaceTokens } = useAuth();
  const [form, setForm] = useState({ current_password: "", new_password: "", new_password_confirm: "" });
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const [saving, setSaving] = useState(false);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setSaving(true);
    try {
      const { data } = await client.post("/auth/password/change/", form);
      replaceTokens(data);
      setForm({ current_password: "", new_password: "", new_password_confirm: "" });
      setSuccess("Password updated. You've been logged out on every other device.");
    } catch (err) {
      setError(parseApiError(err, "Couldn't update your password."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit}>
      <Panel className="space-y-4">
        <h2 className="font-display text-lg text-ink">{hasPassword ? "Change Password" : "Set a Password"}</h2>
        {!hasPassword && (
          <p className="text-xs text-ink/50">You sign in with Google. Set a password to also log in with your email.</p>
        )}
        {error && <Alert variant="error">{error}</Alert>}
        {success && <Alert variant="success">{success}</Alert>}
        {hasPassword && (
          <FormField label="Current password" type="password" name="current_password" value={form.current_password} onChange={handleChange} required autoComplete="current-password" />
        )}
        <FormField label="New password" type="password" name="new_password" value={form.new_password} onChange={handleChange} required autoComplete="new-password" />
        <FormField label="Confirm new password" type="password" name="new_password_confirm" value={form.new_password_confirm} onChange={handleChange} required autoComplete="new-password" />
        <Button type="submit" isLoading={saving}>
          {hasPassword ? "Change Password" : "Set Password"}
        </Button>
      </Panel>
    </form>
  );
}

/** Trader -> vet application: licence number, document, specialization, fee. */
export function VetApplicationPanel({ onApplied }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ pvmc_license_number: "", specialization: "", consultation_fee: "" });
  const [document, setDocument] = useState(null);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setSaving(true);
    try {
      const data = new FormData();
      Object.entries(form).forEach(([k, v]) => data.append(k, v));
      data.append("pvmc_document", document);
      const { data: updated } = await client.post("/auth/vet-application/", data, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      onApplied(updated);
    } catch (err) {
      setError(parseApiError(err, "Couldn't submit your application."));
    } finally {
      setSaving(false);
    }
  };

  if (!open) {
    return (
      <Panel className="flex items-center justify-between gap-4">
        <div>
          <h2 className="font-display text-lg text-ink">Are you a veterinarian?</h2>
          <p className="text-xs text-ink/50">Offer paid online consultations to farmers once your PVMC licence is verified.</p>
        </div>
        <Button size="compact" variant="secondary" onClick={() => setOpen(true)}>
          Apply
        </Button>
      </Panel>
    );
  }

  return (
    <form onSubmit={submit}>
      <Panel className="space-y-4">
        <h2 className="font-display text-lg text-ink">Apply as a Veterinarian</h2>
        <p className="text-xs text-ink/50">
          Your account becomes a vet account. You'll appear in the vet directory once an admin verifies your licence.
        </p>
        {error && <Alert variant="error">{error}</Alert>}
        <FormField label="PVMC licence number" name="pvmc_license_number" value={form.pvmc_license_number} onChange={handleChange} required />
        <FormField label="Specialization" name="specialization" value={form.specialization} onChange={handleChange} required placeholder="e.g. Large animal medicine" />
        <FormField label="Consultation fee (PKR)" name="consultation_fee" type="number" min="0" value={form.consultation_fee} onChange={handleChange} required />
        <div>
          <label className="block text-xs font-mono uppercase tracking-wide text-ink/60 mb-1">PVMC licence photo or PDF</label>
          <input
            type="file"
            accept="image/*,application/pdf"
            required
            onChange={(e) => setDocument(e.target.files[0] ?? null)}
            className="w-full border border-line bg-paper px-3 py-2 text-sm"
          />
        </div>
        <div className="flex gap-2">
          <Button type="submit" isLoading={saving} disabled={!document}>
            Submit Application
          </Button>
          <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
        </div>
      </Panel>
    </form>
  );
}

/** Permanent account deletion, behind an explicit typed confirmation. */
export function DeleteAccountPanel({ hasPassword }) {
  const { clearSession } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [error, setError] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setDeleting(true);
    try {
      await client.post("/auth/account/delete/", { password });
      clearSession();
      navigate("/");
    } catch (err) {
      setError(parseApiError(err, "Couldn't delete your account."));
      setDeleting(false);
    }
  };

  return (
    <Panel className="space-y-3 border-clay/40">
      <h2 className="font-display text-lg text-clay">Delete Account</h2>
      <p className="text-xs text-ink/50">
        Removes your name, email, phone, CNIC, documents and photo, and takes down your open listings. Payment
        records are kept as required for accounting. This can't be undone.
      </p>
      {!open ? (
        <Button size="compact" variant="destructive" onClick={() => setOpen(true)}>
          Delete my account
        </Button>
      ) : (
        <form onSubmit={submit} className="space-y-3">
          {error && <Alert variant="error">{error}</Alert>}
          {hasPassword && (
            <FormField label="Your password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
          )}
          <FormField label='Type "DELETE" to confirm' value={confirmText} onChange={(e) => setConfirmText(e.target.value)} required />
          <div className="flex gap-2">
            <Button type="submit" variant="destructive" isLoading={deleting} disabled={confirmText !== "DELETE"}>
              Permanently delete
            </Button>
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
          </div>
        </form>
      )}
    </Panel>
  );
}

const EMAIL_SETTINGS = [
  ["email_bidding", "Auctions and bids", "Outbid alerts, auctions won or ended."],
  ["email_messages", "New messages", "At most one email every 15 minutes while a chat is active."],
  ["email_listings", "Your listings", "Approval, expiry reminders, promotions, sales."],
  ["email_vet", "Vet consultations", "Bookings, confirmations, reminders, prescriptions."],
];

/** Which notification emails to receive. Account and payment emails always go out. */
export function NotificationSettingsPanel() {
  const [prefs, setPrefs] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    client.get("/notifications/preferences/").then(({ data }) => setPrefs(data)).catch(() => setError("Couldn't load your email settings."));
  }, []);

  const toggle = async (field) => {
    const next = { ...prefs, [field]: !prefs[field] };
    setPrefs(next);
    try {
      const { data } = await client.patch("/notifications/preferences/", { [field]: next[field] });
      setPrefs(data);
    } catch {
      setPrefs(prefs);
      setError("Couldn't save that change.");
    }
  };

  return (
    <Panel className="space-y-3">
      <h2 className="font-display text-lg text-ink">Email Notifications</h2>
      <p className="text-xs text-ink/50">
        You'll always see notifications in the app. Account, security and payment emails can't be turned off.
      </p>
      {error && <Alert variant="error">{error}</Alert>}
      {prefs &&
        EMAIL_SETTINGS.map(([field, label, hint]) => (
          <label key={field} className="flex items-start gap-3 cursor-pointer">
            <input type="checkbox" className="mt-1" checked={prefs[field]} onChange={() => toggle(field)} />
            <span>
              <span className="block text-sm text-ink">{label}</span>
              <span className="block text-xs text-ink/50">{hint}</span>
            </span>
          </label>
        ))}
    </Panel>
  );
}
