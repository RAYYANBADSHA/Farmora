const VARIANTS = {
  positive: "bg-forest-light text-forest",
  negative: "bg-clay-light text-clay",
  neutral: "bg-line/40 text-ink/60",
};

/** Badge — variant: positive | negative | neutral. Always a short label, never a sentence. */
export default function Badge({ variant = "neutral", children, className = "" }) {
  return (
    <span
      className={`inline-block font-mono text-[11px] uppercase tracking-wide px-2 py-1 rounded-full ${VARIANTS[variant]} ${className}`}
    >
      {children}
    </span>
  );
}
