import { Link, useLocation } from "react-router-dom";
import { useI18n } from "../../i18n/context";

// Full-height app screens where a footer would sit under the fold of a
// fixed layout and only get in the way.
const HIDDEN_ON = [/^\/messages/, /^\/consultation\//];

export default function Footer() {
  const { t } = useI18n();
  const { pathname } = useLocation();
  if (HIDDEN_ON.some((pattern) => pattern.test(pathname))) return null;

  const column = (title, links) => (
    <div>
      <p className="font-mono text-xs uppercase tracking-widest text-ink/50 mb-3">{title}</p>
      <ul className="space-y-2 text-sm">
        {links.map(([to, label]) => (
          <li key={to}>
            <Link to={to} className="text-ink/70 hover:text-ink">
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );

  return (
    <footer className="border-t border-line bg-paper-raised mt-16">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-10 grid gap-8 grid-cols-2 md:grid-cols-4">
        <div className="col-span-2 md:col-span-1">
          <p className="font-display text-2xl font-semibold text-ink">Farmora</p>
          <p className="text-sm text-ink/60 mt-2 max-w-xs">{t("footer.tagline")}</p>
        </div>
        {column(t("footer.marketplace"), [
          ["/?animal_type=COW#listings", t("home.cat.cows")],
          ["/?animal_type=GOAT#listings", t("home.cat.goats")],
          ["/?animal_type=SHEEP#listings", t("home.cat.sheep")],
          ["/health/vets", t("footer.vets")],
          ["/listings/new", t("footer.sell")],
        ])}
        {column(t("footer.help"), [
          ["/how-it-works", t("footer.howItWorks")],
          ["/faq", t("footer.faq")],
          ["/safety", t("footer.safety")],
          ["/contact", t("footer.contact")],
        ])}
        {column(t("footer.company"), [
          ["/about", t("footer.about")],
          ["/terms", t("footer.terms")],
          ["/privacy", t("footer.privacy")],
        ])}
      </div>
      <div className="border-t border-line">
        <p className="max-w-6xl mx-auto px-4 sm:px-6 py-4 text-xs text-ink/50">
          {t("footer.copyright", { year: new Date().getFullYear() })}
        </p>
      </div>
    </footer>
  );
}
