import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import client from "../../api/client";
import { formatCurrency } from "../../utils/formatCurrency";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import { ADMIN_NAV } from "../../components/layout/adminNav";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import ErrorState from "../../components/ui/ErrorState";
import { usePageTitle } from "../../hooks/usePageTitle";


function Row({ label, value }) {
  if (value === undefined || value === null || value === "") return null;
  return (
    <div className="flex justify-between gap-4 py-2 border-b border-line text-sm">
      <span className="text-ink/50">{label}</span>
      <span className="text-ink text-end">{value}</span>
    </div>
  );
}

export default function AdminUserDetail() {
  usePageTitle("Admin · User");
  const { id } = useParams();
  const [u, setU] = useState(null);
  const [status, setStatus] = useState("loading");
  const [actioning, setActioning] = useState(false);

  const load = () => {
    setStatus("loading");
    client
      .get(`/auth/admin/users/${id}/`)
      .then(({ data }) => {
        setU(data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, [id]);

  const moderate = async (action) => {
    if (action === "ban" && !window.confirm("Ban this account permanently? This can be reversed later, but the user will lose access immediately.")) {
      return;
    }
    setActioning(true);
    try {
      await client.post(`/auth/admin/users/${id}/moderate/`, { action });
      load();
    } finally {
      setActioning(false);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Admin Dashboard" items={ADMIN_NAV}>
        <Link to="/dashboard/admin/users" className="font-mono text-xs uppercase tracking-widest text-ink/50 hover:text-ink">
          &larr; All Users
        </Link>

        {status === "error" && <ErrorState onRetry={load} />}

        {status === "ready" && u && (
          <div className="mt-4 max-w-2xl">
            <div className="flex items-center justify-between flex-wrap gap-3 mb-6">
              <div>
                <h3 className="font-display text-2xl text-ink flex items-center gap-2 flex-wrap">
                  {u.username}
                  <Badge variant="neutral">{u.role}</Badge>
                  {!u.is_active ? (
                    <Badge variant="negative">Banned</Badge>
                  ) : u.is_suspended ? (
                    <Badge variant="negative">Suspended</Badge>
                  ) : (
                    <Badge variant="positive">Active</Badge>
                  )}
                </h3>
              </div>
              <div className="flex gap-2">
                {u.is_suspended ? (
                  <Button size="compact" variant="secondary" isLoading={actioning} onClick={() => moderate("unsuspend")}>
                    Unsuspend
                  </Button>
                ) : (
                  <Button size="compact" variant="secondary" isLoading={actioning} onClick={() => moderate("suspend")}>
                    Suspend
                  </Button>
                )}
                {u.is_active ? (
                  <Button size="compact" variant="destructive" isLoading={actioning} onClick={() => moderate("ban")}>
                    Ban
                  </Button>
                ) : (
                  <Button size="compact" isLoading={actioning} onClick={() => moderate("unban")}>
                    Unban
                  </Button>
                )}
              </div>
            </div>

            <div className="w-16 h-16 rounded-full bg-forest-light overflow-hidden mb-6">
              {u.profile_picture && (
                <img src={u.profile_picture} alt={u.username} className="w-full h-full object-cover" />
              )}
            </div>

            <h4 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-1">Contact</h4>
            <Row label="Email" value={u.email} />
            <Row label="Email Verified" value={u.email_verified ? "Yes" : "No"} />
            <Row label="Phone" value={u.phone_number || "Not provided"} />
            <Row label="Phone Verified" value={u.phone_verified ? "Yes" : "No"} />
            <Row label="Location" value={u.location} />

            <h4 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-1 mt-6">Verification</h4>
            <Row label="CNIC Number" value={u.cnic_number} />
            <Row label="CNIC Verified" value={u.cnic_verified ? "Yes" : "No"} />
            <Row label="CNIC Document Uploaded" value={u.has_cnic_document ? "Yes" : "No"} />
            {u.role === "VET" && (
              <>
                <Row label="PVMC License Number" value={u.pvmc_license_number} />
                <Row label="PVMC Verified" value={u.pvmc_verified ? "Yes" : "No"} />
                <Row label="PVMC Document Uploaded" value={u.has_pvmc_document ? "Yes" : "No"} />
                <Row label="Specialization" value={u.specialization} />
                <Row
                  label="Consultation Fee"
                  value={u.consultation_fee != null ? formatCurrency(u.consultation_fee) : null}
                />
              </>
            )}

            <h4 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-1 mt-6">Reputation</h4>
            <Row
              label="Rating"
              value={u.rating_count > 0 ? `${Number(u.rating_average).toFixed(1)} ★ (${u.rating_count} reviews)` : "No reviews yet"}
            />
            <Row label="Trust Level" value={u.trust_level} />

            <h4 className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-1 mt-6">Account</h4>
            <Row label="Joined" value={new Date(u.date_joined).toLocaleDateString()} />
          </div>
        )}
      </DashboardShell>
    </div>
  );
}
