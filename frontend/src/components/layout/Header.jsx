import { useEffect, useState, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import { useI18n } from "../../i18n/context";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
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
  const { t } = useI18n();
  const [notifications, setNotifications] = useState([]);
  const [open, setOpen] = useState(false);
  const panelRef = useRef(null);

  useEffect(() => {
    if (!user) return;
    // NEW_MESSAGE notifications are handled entirely by the Messages
    // button's own badge (see MessagesLink below) — showing them here
    // too was double-notifying for the same event, once as a message
    // and once as a generic notification for the same thing.
    client
      .get("/notifications/")
      .then(({ data }) => setNotifications((data.results ?? data).filter((n) => n.notification_type !== "NEW_MESSAGE")));
  }, [user]);

  useNotificationSocket(!!user, (notification) => {
    if (notification.notification_type === "NEW_MESSAGE") return;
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
        {t("nav.notifications")}
        {unreadCount > 0 && (
          <span className="absolute -top-1.5 -end-3 bg-clay text-paper text-[10px] rounded-full w-4 h-4 flex items-center justify-center">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute end-0 mt-2 w-[min(20rem,calc(100vw-2rem))] max-h-96 overflow-y-auto border border-line bg-paper-raised shadow-float z-50">
          {notifications.length === 0 ? (
            <p className="p-4 text-sm text-ink/40">{t("nav.noNotifications")}</p>
          ) : (
            notifications.slice(0, 15).map((n) => (
              <div key={n.id} className="w-full text-start px-4 py-3 border-b border-line text-sm text-ink/70">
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
  const { t } = useI18n();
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
      {t("nav.messages")}
      {unreadCount > 0 && (
        <span className="absolute -top-1.5 -end-3 bg-clay text-paper text-[10px] rounded-full w-4 h-4 flex items-center justify-center">
          {unreadCount > 9 ? "9+" : unreadCount}
        </span>
      )}
    </Link>
  );
}

function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === "dark";

  return (
    <button
      onClick={toggleTheme}
      aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
      title={isDark ? "Switch to light mode" : "Switch to dark mode"}
      className="text-ink/70 hover:text-ink"
    >
      {isDark ? (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="12" cy="12" r="5" />
          <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" />
        </svg>
      ) : (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79Z" />
        </svg>
      )}
    </button>
  );
}

function LanguageToggle() {
  const { lang, setLang, t } = useI18n();
  return (
    <button
      type="button"
      onClick={() => setLang(lang === "ur" ? "en" : "ur")}
      aria-label={t("nav.languageLabel")}
      title={t("nav.languageLabel")}
      className="text-ink/70 hover:text-ink text-sm"
      lang={lang === "ur" ? "en" : "ur"}
    >
      {t("nav.language")}
    </button>
  );
}

const linkClass = "text-ink/70 hover:text-ink";

/**
 * Two layouts from one set of links. Desktop (lg+): everything inline.
 * Below lg: logo, notifications, a menu button; the rest opens as a
 * full-width panel — nine links in one row simply don't fit on a phone,
 * which is where most farmers will use the site.
 */
export default function Header() {
  const { user, logout } = useAuth();
  const { t } = useI18n();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);

  // Close the mobile menu whenever the page changes.
  useEffect(() => setMenuOpen(false), [location.pathname, location.search]);

  const links = user ? (
    <>
      {DASHBOARD_ROUTE[user.role] && (
        <Link to={DASHBOARD_ROUTE[user.role]} className={linkClass}>{t("nav.dashboard")}</Link>
      )}
      <Link to="/health" className={linkClass}>{t("nav.health")}</Link>
      <MessagesLink />
      <Link to="/profile" className={linkClass}>{t("nav.profile")}</Link>
      {user.is_staff && <Link to="/dashboard/admin" className={linkClass}>{t("nav.admin")}</Link>}
    </>
  ) : (
    <>
      <Link to="/health" className={linkClass}>{t("nav.health")}</Link>
    </>
  );

  const actions = user ? (
    <>
      {user.role === "TRADER" && (
        <Link to="/listings/new">
          <Button size="compact">{t("nav.listAnimal")}</Button>
        </Link>
      )}
      <button onClick={logout} className="text-clay hover:underline text-start">
        {t("nav.logout")}
      </button>
    </>
  ) : (
    <>
      <Link to="/login?next=%2Flistings%2Fnew">
        <Button size="compact">{t("nav.listAnimal")}</Button>
      </Link>
      <Link to="/login" className="text-ink hover:text-forest">{t("nav.login")}</Link>
      <Link to="/register">
        <Button size="compact" variant="secondary">{t("nav.join")}</Button>
      </Link>
    </>
  );

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-paper-raised">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3 lg:py-4 flex justify-between items-center gap-4">
        <Link to="/" className="flex items-baseline gap-2 shrink-0">
          <span className="font-display text-2xl font-semibold text-ink">Farmora</span>
          <span className="hidden sm:inline font-mono text-[10px] uppercase tracking-widest text-gold-dark">
            {t("nav.tagline")}
          </span>
        </Link>

        {/* Desktop */}
        <nav className="hidden lg:flex items-center gap-5 text-sm">
          {links}
          <NotificationBell />
          <ThemeToggle />
          <LanguageToggle />
          {user && (
            <span className="text-ink/70 max-w-[10rem] truncate">
              {user.public_name}
            </span>
          )}
          {actions}
        </nav>

        {/* Mobile / tablet */}
        <div className="flex lg:hidden items-center gap-4 text-sm">
          <NotificationBell />
          <button
            type="button"
            onClick={() => setMenuOpen((open) => !open)}
            aria-expanded={menuOpen}
            aria-controls="mobile-menu"
            aria-label={menuOpen ? t("nav.closeMenu") : t("nav.menu")}
            className="p-2 -m-2 text-ink"
          >
            {menuOpen ? (
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            ) : (
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M3 6h18M3 12h18M3 18h18" />
              </svg>
            )}
          </button>
        </div>
      </div>

      {menuOpen && (
        <nav id="mobile-menu" className="lg:hidden border-t border-line bg-paper-raised">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 flex flex-col gap-4 text-base">
            {user && <p className="text-sm text-ink/50">{user.public_name}</p>}
            {links}
            <div className="flex items-center gap-6 pt-2 border-t border-line">
              <ThemeToggle />
              <LanguageToggle />
            </div>
            <div className="flex flex-wrap items-center gap-4">{actions}</div>
          </div>
        </nav>
      )}
    </header>
  );
}
