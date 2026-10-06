const VARIANTS = {
  info: "border-gold bg-paper-raised",
  success: "border-forest bg-forest-light",
  warning: "border-gold-dark bg-paper-raised",
  error: "border-clay bg-clay-light",
};

const TEXT_VARIANTS = {
  info: "text-ink",
  success: "text-forest",
  warning: "text-ink",
  error: "text-clay",
};

/** Alert — for standing conditions, not transient confirmations (that's Toast). variant: info | success | warning | error */
export default function Alert({ variant = "info", children, className = "" }) {
  return (
    <div className={`border-s-4 px-4 py-3 ${VARIANTS[variant]} ${className}`}>
      <p className={`text-sm ${TEXT_VARIANTS[variant]}`}>{children}</p>
    </div>
  );
}
