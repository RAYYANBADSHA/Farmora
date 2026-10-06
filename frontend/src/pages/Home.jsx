import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import client from "../api/client";
import { useI18n } from "../i18n/context";
import { usePageTitle } from "../hooks/usePageTitle";
import Header from "../components/layout/Header";
import PageContainer from "../components/layout/PageContainer";
import ListingCard from "../components/domain/ListingCard";
import ListingFilters from "../components/domain/ListingFilters";
import StarRating from "../components/domain/StarRating";
import AnimalIcon from "../components/domain/AnimalIcon";
import Pagination from "../components/ui/Pagination";
import { useRecommendedListings } from "../hooks/useRecommendedListings";
import EmptyState from "../components/ui/EmptyState";
import ErrorState from "../components/ui/ErrorState";
import { ListingCardSkeleton } from "../components/ui/Skeleton";

// URL params that aren't listing filters: pagination, and the language
// switch (?lang=ur, handled by I18nProvider).
const NON_FILTER_PARAMS = new Set(["page", "lang"]);

const listingParams = (searchParams) => {
  const params = Object.fromEntries(searchParams);
  delete params.lang;
  return params;
};

// Must match REST_FRAMEWORK["PAGE_SIZE"] on the backend.
const PAGE_SIZE = 20;

const CATEGORIES = [
  { key: "home.cat.cows", type: "COW" },
  { key: "home.cat.buffaloes", type: "BUFFALO" },
  { key: "home.cat.goats", type: "GOAT" },
  { key: "home.cat.sheep", type: "SHEEP" },
  { key: "home.cat.camels", type: "CAMEL" },
];

/** Live marketplace numbers — real counts from the API, never hard-coded. */
function MarketStats() {
  const { t } = useI18n();
  const [stats, setStats] = useState(null);
  useEffect(() => {
    client.get("/listings/stats/").then(({ data }) => setStats(data)).catch(() => {});
  }, []);
  const items = [
    ["home.stat.active", stats?.active_listings],
    ["home.stat.sellers", stats?.verified_sellers],
  ];
  return (
    <dl className="md:col-span-2 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:border-t-0 md:pt-0">
      {items.map(([key, value]) => (
        <div key={key}>
          <dt className="font-mono text-xs uppercase tracking-widest text-ink/50">{t(key)}</dt>
          <dd className="font-mono text-2xl text-ink">{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

function HowItWorksStrip() {
  const { t } = useI18n();
  return (
    <section className="border-t border-line bg-paper-raised">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12">
        <div className="flex items-baseline justify-between gap-4 mb-6">
          <h2 className="font-display text-2xl text-ink">{t("home.how.title")}</h2>
          <Link to="/how-it-works" className="text-xs font-mono uppercase tracking-widest text-ink/50 hover:text-ink">
            {t("footer.howItWorks")} →
          </Link>
        </div>
        <ol className="grid md:grid-cols-3 gap-6">
          {[1, 2, 3].map((n) => (
            <li key={n} className="border-t-2 border-gold pt-4">
              <p className="font-mono text-xs text-gold-dark">0{n}</p>
              <h3 className="font-display text-lg text-ink mt-1">{t(`home.how.${n}.title`)}</h3>
              <p className="text-sm text-ink/70 mt-2">{t(`home.how.${n}.body`)}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

/** Real reviews from completed sales — the section hides itself until there are some. */
function RecentReviews() {
  const { t } = useI18n();
  const [reviews, setReviews] = useState([]);
  useEffect(() => {
    client.get("/reviews/recent/").then(({ data }) => setReviews(data)).catch(() => {});
  }, []);
  if (reviews.length === 0) return null;
  return (
    <section className="max-w-6xl mx-auto px-4 sm:px-6 py-12">
      <h2 className="font-display text-2xl text-ink mb-6">{t("home.reviews.title")}</h2>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {reviews.map((r) => (
          <figure key={r.id} className="border border-line bg-paper-raised p-5">
            <StarRating rating={Number(r.rating)} showCount={false} />
            <blockquote className="text-sm text-ink/80 mt-2">"{r.comment}"</blockquote>
            <figcaption className="text-xs text-ink/50 mt-3">
              {r.reviewer_name} ·{" "}
              <Link to={`/users/${r.reviewee}`} className="underline">
                {t("home.reviews.about", { name: r.reviewee_name })}
              </Link>
            </figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}

export default function Home() {
  const { t } = useI18n();
  usePageTitle(null);
  const [searchParams, setSearchParams] = useSearchParams();
  const [heroSearch, setHeroSearch] = useState(searchParams.get("search") || "");
  const [listings, setListings] = useState([]);
  const [count, setCount] = useState(0);
  const [status, setStatus] = useState("loading"); // loading | ready | error

  const load = () => {
    setStatus("loading");
    client
      .get("/listings/", { params: listingParams(searchParams) })
      .then(({ data }) => {
        setListings(data.results ?? data);
        setCount(data.count ?? (data.results ?? data).length);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, [searchParams]);

  const scrollToListings = () => document.getElementById("listings")?.scrollIntoView({ behavior: "smooth" });

  const updateParams = (updates) => {
    const next = new URLSearchParams(searchParams);
    Object.entries(updates).forEach(([key, value]) => {
      if (value === null || value === "") next.delete(key);
      else next.set(key, value);
    });
    next.delete("page"); // any filter change resets pagination
    setSearchParams(next);
  };

  const submitHeroSearch = (e) => {
    e.preventDefault();
    updateParams({ search: heroSearch.trim() || null });
    scrollToListings();
  };

  const goToPage = (page) => {
    const next = new URLSearchParams(searchParams);
    if (page === 1) next.delete("page");
    else next.set("page", String(page));
    setSearchParams(next);
    scrollToListings();
  };

  const hasActiveFilters = [...searchParams.keys()].some((k) => !NON_FILTER_PARAMS.has(k));
  const currentPage = Number(searchParams.get("page") || "1");
  const totalPages = Math.max(1, Math.ceil(count / PAGE_SIZE));
  // Recommendations aren't filterable/paginated server-side, so blending
  // them in only makes sense on the same plain, unfiltered first page they
  // were computed for.
  const isDefaultView = !hasActiveFilters && currentPage === 1;
  const recommendations = useRecommendedListings({ enabled: isDefaultView });

  // Paid featured listings (already ordered first by the API) stay ahead
  // of recommendations — a seller paid for that top slot.
  const featured = listings.filter((l) => l.is_featured);
  const featuredIds = new Set(featured.map((l) => l.id));
  const recommended = recommendations.map((r) => r.listing).filter((l) => !featuredIds.has(l.id));
  const recommendedIds = new Set(recommended.map((l) => l.id));
  const displayListings =
    isDefaultView && recommended.length > 0
      ? [
          ...featured,
          ...recommended,
          ...listings.filter((l) => !featuredIds.has(l.id) && !recommendedIds.has(l.id)),
        ]
      : listings;

  return (
    <div className="min-h-screen bg-paper">
      <Header />

      {/* Hero */}
      <section className="border-b border-line">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12 md:py-16 grid md:grid-cols-5 gap-8 items-end">
          <div className="md:col-span-3">
            <p className="font-mono text-xs uppercase tracking-widest text-gold-dark mb-3">{t("home.eyebrow")}</p>
            <h1 className="font-display text-4xl md:text-5xl leading-tight text-ink">
              {t("home.title1")}
              <br />
              {t("home.title2")}
            </h1>
            <p className="mt-4 text-ink/70 max-w-md">{t("home.subtitle")}</p>
            <form onSubmit={submitHeroSearch} className="mt-6 flex max-w-md">
              <input
                type="search"
                value={heroSearch}
                onChange={(e) => setHeroSearch(e.target.value)}
                placeholder={t("home.searchPlaceholder")}
                aria-label={t("home.searchLabel")}
                className="flex-1 min-w-0 border border-ink bg-paper px-4 py-3 focus:outline-none"
              />
              <button type="submit" className="bg-ink text-paper px-5 py-3 font-medium hover:bg-forest transition">
                {t("home.searchButton")}
              </button>
            </form>
            <div className="mt-3 flex gap-4">
              <a href="#listings" className="text-sm text-ink underline">
                {t("home.browseAll")}
              </a>
              <Link to="/register" className="text-sm text-ink/70 hover:text-ink underline">
                {t("home.becomeSeller")}
              </Link>
            </div>
          </div>

          <MarketStats />
        </div>
      </section>

      {/* Category shortcuts */}
      <section className="border-b border-line">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 grid grid-cols-3 sm:grid-cols-5 gap-2">
          {CATEGORIES.map((c) => {
            const active = searchParams.get("animal_type") === c.type;
            return (
              <button
                key={c.key}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  updateParams({ animal_type: active ? null : c.type });
                  scrollToListings();
                }}
                className={`group flex flex-col items-center gap-2 border px-3 py-4 text-sm font-medium transition ${
                  active ? "bg-ink text-paper border-ink" : "border-line bg-paper-raised text-ink hover:border-ink"
                }`}
              >
                <AnimalIcon
                  type={c.type}
                  className={`h-12 w-auto transition ${active ? "text-paper" : "text-forest group-hover:text-ink"}`}
                />
                {t(c.key)}
              </button>
            );
          })}
        </div>
      </section>

      {/* Listings ledger */}
      <PageContainer>
        <div id="listings" className="flex items-baseline justify-between mb-4 scroll-mt-20">
          <h2 className="font-display text-2xl text-ink">
            {hasActiveFilters ? t("home.listings.filtered") : t("home.listings.active")}
          </h2>
          <span className="font-mono text-xs text-ink/50 uppercase tracking-widest">
            {status === "ready" ? t("home.listings.count", { count }) : ""}
          </span>
        </div>

        <ListingFilters key={searchParams.get("search") || ""} params={searchParams} onChange={updateParams} />

        {status === "loading" && (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
            {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
              <ListingCardSkeleton key={i} />
            ))}
          </div>
        )}

        {status === "error" && <ErrorState onRetry={load} />}

        {status === "ready" && displayListings.length === 0 && (
          <EmptyState
            title={hasActiveFilters ? t("home.empty.filtered") : t("home.empty.none")}
            description={hasActiveFilters ? t("home.empty.filteredHint") : t("home.empty.noneHint")}
          />
        )}

        {status === "ready" && displayListings.length > 0 && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
              {displayListings.map((l) => (
                <ListingCard key={l.id} listing={l} />
              ))}
            </div>
            <Pagination page={currentPage} totalPages={totalPages} onChange={goToPage} />
          </>
        )}
      </PageContainer>

      <HowItWorksStrip />
      <RecentReviews />
    </div>
  );
}
