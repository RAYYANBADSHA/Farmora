import { NavLink } from "react-router-dom";

/**
 * items: [{ to, label }]
 * Active item indicated by a left border + ink text, never a filled
 * background — consistent with the flat/hairline aesthetic (design system §22).
 */
export default function DashboardShell({ title, items, children }) {
  return (
    <div className="grid md:grid-cols-[220px_1fr] gap-8 max-w-6xl mx-auto px-6 py-8">
      <aside className="border-r-0 md:border-r border-line md:pr-6">
        <h2 className="font-display text-xl text-ink mb-4">{title}</h2>
        <nav className="flex md:flex-col gap-1 overflow-x-auto md:overflow-visible">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end
              className={({ isActive }) =>
                `whitespace-nowrap px-3 py-2 text-sm border-l-2 transition-colors ${
                  isActive
                    ? "border-ink text-ink bg-paper-raised"
                    : "border-transparent text-ink/60 hover:text-ink"
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div>{children}</div>
    </div>
  );
}
