/** size: "sm" | "md" */
export default function StarRating({ rating, count, size = "sm", showCount = true }) {
  const rounded = Math.round(rating * 2) / 2; // nearest half star
  const textSize = size === "md" ? "text-base" : "text-sm";

  return (
    <span className={`inline-flex items-center gap-1 ${textSize}`}>
      <span className="text-gold-dark" aria-hidden="true">
        {[1, 2, 3, 4, 5].map((n) => (
          <span key={n}>{n <= rounded ? "★" : n - 0.5 === rounded ? "⯪" : "☆"}</span>
        ))}
      </span>
      <span className="sr-only">{rating.toFixed(1)} out of 5 stars</span>
      {showCount && count !== undefined && <span className="text-ink/40 font-mono text-xs">({count})</span>}
    </span>
  );
}
