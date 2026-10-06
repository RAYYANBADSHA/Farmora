import { useI18n } from "../../i18n/context";

/** Page numbers with gaps: 1 … 4 5 [6] 7 8 … 20 */
function pageList(page, total) {
  const pages = new Set([1, total, page - 1, page, page + 1]);
  if (page <= 3) [2, 3, 4].forEach((p) => pages.add(p));
  if (page >= total - 2) [total - 1, total - 2, total - 3].forEach((p) => pages.add(p));
  const sorted = [...pages].filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);

  const withGaps = [];
  sorted.forEach((p, i) => {
    if (i > 0 && p - sorted[i - 1] > 1) withGaps.push(`gap-${p}`);
    withGaps.push(p);
  });
  return withGaps;
}

export default function Pagination({ page, totalPages, onChange }) {
  const { t } = useI18n();
  if (totalPages <= 1) return null;

  const button = "min-w-9 h-9 px-2 border text-sm font-mono transition disabled:opacity-40 disabled:cursor-not-allowed";

  return (
    <nav aria-label={t("home.page", { page, total: totalPages })} className="flex flex-wrap items-center justify-center gap-1 mt-8">
      <button
        type="button"
        className={`${button} border-line hover:border-ink`}
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
      >
        <span aria-hidden="true" className="rtl:rotate-180 inline-block">←</span>
        <span className="sr-only">{t("home.prev")}</span>
      </button>
      {pageList(page, totalPages).map((item) =>
        typeof item === "string" ? (
          <span key={item} className="px-1 text-ink/40">…</span>
        ) : (
          <button
            key={item}
            type="button"
            aria-current={item === page ? "page" : undefined}
            onClick={() => onChange(item)}
            className={`${button} ${item === page ? "bg-ink text-paper border-ink" : "border-line hover:border-ink"}`}
          >
            {item}
          </button>
        )
      )}
      <button
        type="button"
        className={`${button} border-line hover:border-ink`}
        disabled={page >= totalPages}
        onClick={() => onChange(page + 1)}
      >
        <span aria-hidden="true" className="rtl:rotate-180 inline-block">→</span>
        <span className="sr-only">{t("home.next")}</span>
      </button>
    </nav>
  );
}
