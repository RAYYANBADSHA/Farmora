import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import DashboardShell from "../../components/layout/DashboardShell";
import { ADMIN_NAV } from "../../components/layout/adminNav";
import Button from "../../components/ui/Button";
import ErrorState from "../../components/ui/ErrorState";
import Badge from "../../components/ui/Badge";
import { usePageTitle } from "../../hooks/usePageTitle";


function StatusBadge({ user }) {
  if (!user.is_active) return <Badge variant="negative">Banned</Badge>;
  if (user.is_suspended) return <Badge variant="negative">Suspended</Badge>;
  return <Badge variant="positive">Active</Badge>;
}

export default function AdminUsers() {
  usePageTitle("Admin · Users");
  const [users, setUsers] = useState([]);
  const [status, setStatus] = useState("loading");
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [actioningId, setActioningId] = useState(null);

  const load = () => {
    setStatus("loading");
    const params = {};
    if (search) params.search = search;
    if (roleFilter) params.role = roleFilter;
    client
      .get("/auth/admin/users/", { params })
      .then(({ data }) => {
        setUsers(data.results ?? data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(() => {
    const handle = setTimeout(load, 300); // debounce search input
    return () => clearTimeout(handle);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search, roleFilter]);

  const moderate = async (userId, action) => {
    if (action === "ban" && !window.confirm("Ban this account permanently? This can be reversed later, but the user will lose access immediately.")) {
      return;
    }
    setActioningId(userId);
    try {
      const { data } = await client.post(`/auth/admin/users/${userId}/moderate/`, { action });
      setUsers((prev) => prev.map((u) => (u.id === userId ? data : u)));
    } catch {
      load();
    } finally {
      setActioningId(null);
    }
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <DashboardShell title="Admin Dashboard" items={ADMIN_NAV}>
        <h3 className="font-display text-xl text-ink mb-4">Users</h3>

        <div className="flex gap-2 mb-4">
          <input
            type="text"
            placeholder="Search username or email…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="flex-1 border border-line bg-paper-raised px-3 py-2 text-sm focus:outline-none focus:border-ink"
          />
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            className="border border-line bg-paper-raised px-3 py-2 text-sm"
          >
            <option value="">All Roles</option>
            <option value="TRADER">Trader</option>
            <option value="VET">Vet</option>
          </select>
        </div>

        {status === "error" && <ErrorState onRetry={load} />}

        {status === "ready" && users.length === 0 && <p className="text-sm text-ink/40 py-6">No users match.</p>}

        {status === "ready" && users.length > 0 && (
          <div className="border-t border-line">
            {users.map((u) => (
              <div key={u.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-line py-3">
                <div>
                  <p className="text-ink">
                    <Link to={`/dashboard/admin/users/${u.id}`} className="font-medium hover:underline">
                      {u.username}
                    </Link>{" "}
                    <Badge variant="neutral">{u.role}</Badge> <StatusBadge user={u} />
                  </p>
                  <p className="text-xs text-ink/40">{u.email} · {u.location || "—"}</p>
                </div>
                <div className="flex gap-2">
                  {u.is_suspended ? (
                    <Button size="compact" variant="secondary" isLoading={actioningId === u.id} onClick={() => moderate(u.id, "unsuspend")}>
                      Unsuspend
                    </Button>
                  ) : (
                    <Button size="compact" variant="secondary" isLoading={actioningId === u.id} onClick={() => moderate(u.id, "suspend")}>
                      Suspend
                    </Button>
                  )}
                  {u.is_active ? (
                    <Button size="compact" variant="destructive" isLoading={actioningId === u.id} onClick={() => moderate(u.id, "ban")}>
                      Ban
                    </Button>
                  ) : (
                    <Button size="compact" isLoading={actioningId === u.id} onClick={() => moderate(u.id, "unban")}>
                      Unban
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </DashboardShell>
    </div>
  );
}
