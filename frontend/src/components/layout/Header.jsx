import { useEffect, useState, useRef } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useNotificationSocket } from "../../hooks/useNotificationSocket";
import client from "../../api/client";
import Button from "../ui/Button";

const DASHBOARD_ROUTE = {
  TRADER: "/dashboard",
  VET: "/dashboard/vet",
};

const MESSAGE_BADGE_POLL_MS = 15000;

function NotificationBell() {
  const { user } = useAuth();
  const [notifications, setNotifications] = useState([]);
  const [open, setOpen] = useState(false);
  const panelRef = useRef(null);

  useEffect(() => {
    if (!user) return;
    client.get("/notifications/").then(({ data }) => setNotifications(data.results ?? data));
  }, [user]);

  useNotificationSocket(!!user, (notification) => {
    setNotifications((prev) => [notification, ...prev]);
  });

  useEffect(() => {
    function handleClickOutside(e) {
      if (panelRef.current && !panelRef.current.contains(e.target)) setOpen(false);
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markAllRead = async () => {
    if (unreadCount === 0) return;
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    try {
      await client.post("/notifications/mark-all-read/");
    } catch {
      /* non-critical — local state already updated, will re-sync on next load */
    }
  };

  if (!user) return null;

  return (
    <div className="relative" ref={panelRef}>
      <button
        onClick={() => {
          const willOpen = !open;
          setOpen(willOpen);
          // Opening the panel is "seeing" the notifications — mark them all
          // read then, rather than requiring a click on each one
          // individually (which was the previous, confusing behavior).
          if (willOpen) markAllRead();
        }}
        aria-label={`Notifications${unreadCount ? `, ${unreadCount} unread` : ""}`}
        className="relative text-ink/70 hover:text-ink text-sm"
      >
        Notifications
        {unreadCount > 0 && (
          <span className="absolute -top-1.5 -right-3 bg-clay text-paper text-[10px] rounded-full w-4 h-4 flex items-center justify-center">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-2 w-80 max-h-96 overflow-y-auto border border-line bg-paper-raised shadow-float z-50">
          {notifications.length === 0 ? (
            <p className="p-4 text-sm text-ink/40">No notifications yet.</p>
          ) : (
            notifications.slice(0, 15).map((n) => (
              <div key={n.id} className="w-full text-left px-4 py-3 border-b border-line text-sm text-ink/70">
                {n.message}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}

function MessagesLink() {
  const { user } = useAuth();
  const [unreadCount, setUnreadCount] = useState(0);

  const refresh = () => {
    if (!user) return;
    client
      .get("/messaging/unread-count/")
      .then(({ data }) => setUnreadCount(data.unread_count))
      .catch(() => {
        /* non-critical — badge just won't update this cycle */
      });
  };

  useEffect(refresh, [user]);

  // A new message triggers a NEW_MESSAGE notification — use that as a
  // signal to refresh the badge, rather than opening a second WebSocket
  // connection just for this.
  useNotificationSocket(!!user, (notification) => {
    if (notification.notification_type === "NEW_MESSAGE") refresh();
  });

  useEffect(() => {
    window.addEventListener("focus", refresh);
    window.addEventListener("farmora:messages-read", refresh);
    const interval = setInterval(refresh, MESSAGE_BADGE_POLL_MS);
    return () => {
      window.removeEventListener("focus", refresh);
      window.removeEventListener("farmora:messages-read", refresh);
      clearInterval(interval);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  return (
    <Link to="/messages" className="relative text-ink/70 hover:text-ink">
      Messages
      {unreadCount > 0 && (
        <span className="absolute -top-1.5 -right-3 bg-clay text-paper text-[10px] rounded-full w-4 h-4 flex items-center justify-center">
          {unreadCount > 9 ? "9+" : unreadCount}
        </span>
      )}
    </Link>
  );
}

export default function Header() {
  const { user, logout } = useAuth();

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-paper-raised">
      <div className="max-w-6xl mx-auto px-6 py-4 flex justify-between items-center">
        <Link to="/" className="flex items-baseline gap-2">
          <span className="font-display text-2xl font-semibold text-ink">Farmora</span>
          <span className="font-mono text-[10px] uppercase tracking-widest text-gold-dark">Verified Trade</span>
        </Link>

        {user ? (
          <div className="flex items-center gap-5 text-sm">
            {DASHBOARD_ROUTE[user.role] && (
              <Link to={DASHBOARD_ROUTE[user.role]} className="text-ink/70 hover:text-ink">
                Dashboard
              </Link>
            )}
            <Link to="/health" className="text-ink/70 hover:text-ink">
              Health Center
            </Link>
            <MessagesLink />
            <Link to="/profile" className="text-ink/70 hover:text-ink">
              Profile
            </Link>
            {user.role === "TRADER" && (
              <Link to="/listings/new">
                <Button size="compact">List an Animal</Button>
              </Link>
            )}
            {user.is_staff && (
              <Link to="/dashboard/admin" className="text-ink/70 hover:text-ink">
                Admin
              </Link>
            )}
            <NotificationBell />
            <span className="text-ink/70">
              {user.username} <span className="font-mono text-xs uppercase text-gold-dark">{user.role}</span>
            </span>
            <button onClick={logout} className="text-clay hover:underline">
              Log out
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-4 text-sm">
            <Link to="/health" className="text-ink/70 hover:text-ink">
              Health Center
            </Link>
            <Link to="/login" className="text-ink hover:text-forest">
              Log in
            </Link>
            <Link to="/register">
              <Button size="compact">Join Farmora</Button>
            </Link>
          </div>
        )}
      </div>
    </header>
  );
}
