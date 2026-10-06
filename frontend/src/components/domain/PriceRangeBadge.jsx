/**
 * Predicted fair-price range — the Zillow "Zestimate" pattern: always a
 * range with a visible confidence/provenance signal, never a single hard
 * number a platform could be blamed for being "wrong" about.
 *
 * `compact` renders as a small inline range for listing cards; the
 * default renders a fuller panel (used on the listing detail page) with
 * the disclosed placeholder note when `isStub` is true — matching the
 * project's established pattern of never letting a fallback look like a
 * confident real answer (see WatchButton's sibling components: the
 * disease-check and chatbot stubs disclose the same way).
 */
export default function PriceRangeBadge({ min, max, isStub, compact = false }) {
  if (min == null || max == null) return null;

  const format = (n) =>
    new Intl.NumberFormat("en-PK", { maximumFractionDigits: 0 }).format(n);

  if (compact) {
    return (
      <div className="inline-flex items-baseline gap-1 font-mono text-xs text-ink/70">
        <span className="text-ink/40">Est.</span>
        <span>
          PKR {format(min)}–{format(max)}
        </span>
      </div>
    );
  }

  return (
    <div className="border border-line bg-paper-raised p-3">
      <p className="font-mono text-[10px] uppercase tracking-widest text-ink/40 mb-1">
        AI Estimated Fair Price
      </p>
      <p className="font-display text-lg text-ink">
        PKR {format(min)} – {format(max)}
      </p>
      <p className="mt-1 text-xs text-ink/50">
        {isStub
          ? "Placeholder estimate — the trained pricing model isn't active on this deployment yet."
          : "Based on breed, weight, age, purpose, location, and season."}
      </p>
    </div>
  );
}
