import { useEffect, useState } from "react";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import Badge from "../../components/ui/Badge";

const NAV_ITEMS = [
  { to: "/dashboard/admin", label: "Overview" },
  { to: "/dashboard/admin/verification", label: "Verification Requests" },
  { to: "/dashboard/admin/users", label: "Users" },
];

export default function VerificationRequests() {
  const [requests, setRequests] = useState([]);
  const [status, setStatus] = useState("loading");
  const [actioningKey, setActioningKey] = useState(null);

  const load = () => {
    setStatus("loading");
    client
      .get("/auth/admin/verification-requests/")
      .then(({ data }) => {
        setRequests(data.results ?? data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, []);

  const viewDocument = async (userId, docType) => {
    try {
      // Documents live behind an authenticated endpoint, not a plain URL —
      // fetch as a blob (with the auth header client.js already attaches)
      // and open it locally rather than linking directly.
      const response = await client.get(`/auth/documents/${docType}/${userId}/`, { responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      window.open(url, "_blank");
    } catch {
      alert("Could not load this document.");
    }
  };

  const act = async (userId, field, action) => {
    const key = `${userId}-${field}`;
    setActioningKey(key);
    try {
      await client.post(`/auth/admin/verify/${userId}/`, { field, action });
      setRequests((prev) => prev.filter((r) => !(r.id === userId)));
    } catch {
      load(); // fall back to a real refetch if the optimistic removal might be wrong
    } finally {
      setActioningKey(null);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Admin Dashboard" items={NAV_ITEMS}>
        <h3 className="font-display text-xl text-ink mb-4">Verification Requests</h3>

        {status === "error" && <ErrorState onRetry={load} />}
        {status === "ready" && requests.length === 0 && (
          <EmptyState title="Nothing pending." description="New CNIC/PVMC submissions will appear here." />
        )}

        {status === "ready" && requests.length > 0 && (
          <div className="border-t border-line">
            {requests.map((r) => {
              const docType = r.role === "VET" ? "pvmc" : "cnic";
              const docNumber = r.role === "VET" ? r.pvmc_license_number : r.cnic_number;
              const hasDoc = r.role === "VET" ? r.has_pvmc_document : r.has_cnic_document;
              const key = `${r.id}-${docType}`;
              return (
                <div key={r.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-line py-3">
                  <div>
                    <p className="text-ink">
                      {r.username} <Badge variant="neutral">{r.role}</Badge>
                    </p>
                    <p className="text-xs text-ink/40 font-mono">{docType.toUpperCase()}: {docNumber || "—"}</p>
                  </div>
                  <div className="flex gap-2">
                    <Button size="compact" variant="secondary" disabled={!hasDoc} onClick={() => viewDocument(r.id, docType)}>
                      View Document
                    </Button>
                    <Button
                      size="compact"
                      variant="secondary"
                      isLoading={actioningKey === key}
                      onClick={() => act(r.id, docType, "reject")}
                    >
                      Reject
                    </Button>
                    <Button size="compact" isLoading={actioningKey === key} onClick={() => act(r.id, docType, "approve")}>
                      Approve
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </DashboardShell>
    </div>
  );
}
