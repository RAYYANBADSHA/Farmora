import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import client from "../api/client";
import { parseApiError, parseFieldErrors } from "../utils/parseApiError";
import { checkCnic, checkDisplayName, checkPkPhone, checkText, collectErrors } from "../utils/validators";

const PROFILE_FIELDS = ["display_name", "phone_number", "location", "specialization", "consultation_fee", "profile_picture", "cnic_number"];
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import FormField from "../components/ui/FormField";
import Button from "../components/ui/Button";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import { ChangePasswordPanel, DeleteAccountPanel, NotificationSettingsPanel, VetApplicationPanel } from "../components/domain/AccountPanels";
import { usePageTitle } from "../hooks/usePageTitle";

function VerificationStatus({ verified, hasDocument }) {
  if (verified) return <Badge variant="positive">Verified</Badge>;
  if (hasDocument) return <Badge variant="neutral">Pending Review</Badge>;
  return <Badge variant="negative">Not Submitted</Badge>;
}

export default function Profile() {
  usePageTitle("Your profile");
  const { reloadProfile } = useAuth();
  const [profile, setProfile] = useState(null);
  const [status, setStatus] = useState("loading");
  const [form, setForm] = useState({
    display_name: "", phone_number: "", location: "", cnic_number: "", specialization: "", consultation_fee: "",
  });
  const [profilePicture, setProfilePicture] = useState(null);
  const [cnicDocument, setCnicDocument] = useState(null);
  const [pvmcDocument, setPvmcDocument] = useState(null);
  const [error, setError] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [success, setSuccess] = useState(null);
  const [saving, setSaving] = useState(false);
  const [savingCnic, setSavingCnic] = useState(false);

  const load = () => {
    setStatus("loading");
    client
      .get("/auth/profile/")
      .then(({ data }) => {
        setProfile(data);
        setForm({
          display_name: data.display_name || "",
          phone_number: data.phone_number || "",
          location: data.location || "",
          cnic_number: data.cnic_number || "",
          specialization: data.specialization || "",
          consultation_fee: data.consultation_fee || "",
        });
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, []);

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setFieldErrors((prev) => ({ ...prev, [e.target.name]: null }));
  };

  const saveProfile = async (e) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    const problems = collectErrors({
      display_name: () => checkDisplayName(form.display_name),
      phone_number: () => checkPkPhone(form.phone_number),
      location: () => checkText(form.location, "Location", { required: false }),
      ...(profile.role === "VET" && {
        specialization: () => checkText(form.specialization, "Specialization", { min: 3, required: false }),
        consultation_fee: () =>
          form.consultation_fee !== "" && (Number(form.consultation_fee) < 0 || Number(form.consultation_fee) > 50000)
            ? "Consultation fee must be between Rs. 0 and Rs. 50,000."
            : null,
      }),
    });
    setFieldErrors(problems);
    if (Object.keys(problems).length) return;
    setSaving(true);
    try {
      const data = new FormData();
      data.append("display_name", form.display_name);
      data.append("phone_number", form.phone_number);
      data.append("location", form.location);
      if (profile.role === "VET") {
        data.append("specialization", form.specialization);
        if (form.consultation_fee !== "") data.append("consultation_fee", form.consultation_fee);
      }
      if (profilePicture) data.append("profile_picture", profilePicture);
      const { data: updated } = await client.patch("/auth/profile/", data, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setProfile(updated);
      setProfilePicture(null);
      setSuccess("Profile updated.");
      reloadProfile();
    } catch (err) {
      const { fields, general } = parseFieldErrors(err, PROFILE_FIELDS, "Could not update your profile.");
      setFieldErrors(fields);
      if (!Object.keys(fields).length) setError(general);
    } finally {
      setSaving(false);
    }
  };

  const uploadDocument = async (field, file) => {
    setError(null);
    setSuccess(null);
    try {
      const data = new FormData();
      data.append(field, file);
      const { data: updated } = await client.patch("/auth/profile/", data, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setProfile(updated);
      setSuccess("Document uploaded — an admin will review it shortly.");
    } catch (err) {
      setError(parseApiError(err, "Could not upload document."));
    }
  };

  const saveCnicNumber = async () => {
    setError(null);
    setSuccess(null);
    const cnicProblem = checkCnic(form.cnic_number);
    setFieldErrors((prev) => ({ ...prev, cnic_number: cnicProblem }));
    if (cnicProblem) return;
    setSavingCnic(true);
    try {
      const { data: updated } = await client.patch("/auth/profile/", { cnic_number: form.cnic_number });
      setProfile(updated);
      setSuccess("CNIC number saved. Upload a document below to submit it for verification.");
    } catch (err) {
      const { fields, general } = parseFieldErrors(err, ["cnic_number"], "Could not save CNIC number.");
      setFieldErrors((prev) => ({ ...prev, ...fields }));
      if (!fields.cnic_number) setError(general);
    } finally {
      setSavingCnic(false);
    }
  };

  if (status === "loading" || !profile) {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <p className="p-6 text-ink/50 font-mono text-sm">Loading…</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="max-w-xl mx-auto px-4 py-10 space-y-6">
        <div>
          <h1 className="font-display text-2xl text-ink">Your Profile</h1>
          <p className="text-sm text-ink/50">
            {profile.public_name} · <span className="font-mono text-xs uppercase text-gold-dark">{profile.role}</span>
          </p>
        </div>

        {error && <Alert variant="error">{error}</Alert>}
        {success && <Alert variant="success">{success}</Alert>}

        <form onSubmit={saveProfile}>
          <Panel className="space-y-4">
            <h2 className="font-display text-lg text-ink">Contact Information</h2>
            <FormField
              label="Display Name"
              name="display_name"
              value={form.display_name}
              onChange={handleChange}
              maxLength={60}
              error={fieldErrors.display_name}
              hint="The name other people see on your listings, bids and messages. Leave blank to use your full name."
            />
            <FormField label="Email" value={profile.email} disabled hint="Contact support to change your email." />
            <FormField label="Phone Number" name="phone_number" type="tel" inputMode="tel" value={form.phone_number} onChange={handleChange} maxLength={16} placeholder="03001234567" error={fieldErrors.phone_number} hint="Pakistani mobile number. Buyers see it only when they tap “Show number”." />
            <FormField label="Location" name="location" value={form.location} onChange={handleChange} maxLength={255} error={fieldErrors.location} />
            {profile.role === "VET" && (
              <>
                <FormField label="Specialization" name="specialization" value={form.specialization} onChange={handleChange} maxLength={255} error={fieldErrors.specialization} />
                <FormField label="Consultation Fee (PKR)" name="consultation_fee" type="number" min="0" max="50000" value={form.consultation_fee} onChange={handleChange} error={fieldErrors.consultation_fee} />
              </>
            )}
            <div>
              <label className="block text-xs font-mono uppercase tracking-wide text-ink/60 mb-1">Profile Picture</label>
              <input
                type="file"
                accept="image/*"
                onChange={(e) => setProfilePicture(e.target.files[0] ?? null)}
                className="w-full border border-line bg-paper px-3 py-2 text-sm"
              />
            </div>
            <Button type="submit" isLoading={saving}>
              Save Changes
            </Button>
          </Panel>
        </form>

        {profile.role === "TRADER" && (
          <Panel className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg text-ink">Identity Verification</h2>
              <VerificationStatus verified={profile.cnic_verified} hasDocument={profile.has_cnic_document} />
            </div>
            <p className="text-xs text-ink/40">
              {profile.cnic_verified
                ? "Your account shows a Verified badge on every listing and bid — buyers and sellers trust it more."
                : "Optional, but recommended: add your CNIC and a document photo to earn the Verified badge shown next to your name."}
            </p>
            <div>
              <div className="flex gap-2 items-end">
                <div className="flex-1">
                  <FormField
                    label="CNIC Number"
                    name="cnic_number"
                    value={form.cnic_number}
                    onChange={handleChange}
                    inputMode="numeric"
                    maxLength={15}
                    placeholder="35202-1234567-1"
                    error={fieldErrors.cnic_number}
                    className="h-10"
                  />
                </div>
                <Button
                  size="compact"
                  className="h-10"
                  isLoading={savingCnic}
                  disabled={!form.cnic_number || form.cnic_number === profile.cnic_number}
                  onClick={saveCnicNumber}
                >
                  Save
                </Button>
              </div>
              <p className="text-ink/40 text-xs mt-1">Format: XXXXX-XXXXXXX-X</p>
            </div>
            <div>
              <input
                type="file"
                accept="image/*,application/pdf"
                onChange={(e) => setCnicDocument(e.target.files[0] ?? null)}
                className="w-full border border-line bg-paper px-3 py-2 text-sm"
              />
              <Button
                size="compact"
                className="mt-2"
                disabled={!cnicDocument}
                onClick={() => uploadDocument("cnic_document", cnicDocument)}
              >
                {profile.has_cnic_document ? "Re-upload CNIC" : "Upload CNIC"}
              </Button>
            </div>
          </Panel>
        )}

        {profile.role === "VET" && (
          <Panel className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg text-ink">PVMC License Verification</h2>
              <VerificationStatus verified={profile.pvmc_verified} hasDocument={profile.has_pvmc_document} />
            </div>
            <p className="text-sm text-ink/50">
              License #: <span className="font-mono">{profile.pvmc_license_number || "—"}</span>
            </p>
            <p className="text-xs text-ink/40">
              {profile.pvmc_verified
                ? "Verified vets are shown to farmers seeking consultation."
                : "Upload a clear photo of your PVMC license. An admin will review it."}
            </p>
            <div>
              <input
                type="file"
                accept="image/*,application/pdf"
                onChange={(e) => setPvmcDocument(e.target.files[0] ?? null)}
                className="w-full border border-line bg-paper px-3 py-2 text-sm"
              />
              <Button
                size="compact"
                className="mt-2"
                disabled={!pvmcDocument}
                onClick={() => uploadDocument("pvmc_document", pvmcDocument)}
              >
                {profile.has_pvmc_document ? "Re-upload License" : "Upload License"}
              </Button>
            </div>
          </Panel>
        )}

        {profile.role === "TRADER" && <VetApplicationPanel onApplied={(updated) => { setProfile(updated); reloadProfile(); }} />}
        <NotificationSettingsPanel />
        <ChangePasswordPanel hasPassword={profile.has_password} />
        <DeleteAccountPanel hasPassword={profile.has_password} />
      </div>
    </div>
  );
}
