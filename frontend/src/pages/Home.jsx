import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import client from "../api/client";
import Header from "../components/layout/Header";
import PageContainer from "../components/layout/PageContainer";
import ListingCard from "../components/domain/ListingCard";
import ListingFilters from "../components/domain/ListingFilters";
import EmptyState from "../components/ui/EmptyState";
import ErrorState from "../components/ui/ErrorState";
import Button from "../components/ui/Button";
import { ListingCardSkeleton } from "../components/ui/Skeleton";

export default function Home() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [listings, setListings] = useState([]);
  const [count, setCount] = useState(0);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrev, setHasPrev] = useState(false);
  const [status, setStatus] = useState("loading"); // loading | ready | error

  const load = () => {
    setStatus("loading");
    client
      .get("/listings/", { params: Object.fromEntries(searchParams) })
      .then(({ data }) => {
        setListings(data.results ?? data);
        setCount(data.count ?? (data.results ?? data).length);
        setHasNext(!!data.next);
        setHasPrev(!!data.previous);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, [searchParams]);

  const updateParams = (updates) => {
    const next = new URLSearchParams(searchParams);
    Object.entries(updates).forEach(([key, value]) => {
      if (value === null || value === "") next.delete(key);
      else next.set(key, value);
    });
    next.delete("page"); // any filter change resets pagination
    setSearchParams(next);
  };

  const changePage = (direction) => {
    const next = new URLSearchParams(searchParams);
    const current = Number(next.get("page") || "1");
    next.set("page", String(current + direction));
    setSearchParams(next);
    window.scrollTo({ top: document.getElementById("listings")?.offsetTop ?? 0, behavior: "smooth" });
  };

  const hasActiveFilters = [...searchParams.keys()].some((k) => k !== "page");

  return (
    <div className="min-h-screen bg-paper">
      <Header />

      {/* Hero */}
      <section className="border-b border-line">
        <div className="max-w-6xl mx-auto px-6 py-16 grid md:grid-cols-5 gap-8 items-end">
          <div className="md:col-span-3">
            <p className="font-mono text-xs uppercase tracking-widest text-gold-dark mb-3">
              Lumpy Skin &amp; Foot-and-Mouth Screening · Live Auctions
            </p>
            <h1 className="font-display text-4xl md:text-5xl leading-tight text-ink">
              Trade livestock with proof,
              <br />
              not promises.
            </h1>
            <p className="mt-4 text-ink/70 max-w-md">
              Every listing carries a health screen, a fair-price estimate, and a
              verified seller — before you ever place a bid.
            </p>
            <div className="mt-6 flex gap-3">
              <a href="#listings" className="bg-ink text-paper px-5 py-3 font-medium hover:bg-forest transition">
                Browse Listings
              </a>
              <a href="/register" className="border border-ink px-5 py-3 font-medium hover:bg-forest-light transition">
                Become a Seller
              </a>
            </div>
          </div>

          <dl className="md:col-span-2 grid grid-cols-2 gap-x-6 gap-y-4 border-t border-line pt-4 md:border-t-0 md:pt-0">
            <div>
              <dt className="font-mono text-xs uppercase tracking-widest text-ink/50">Active Listings</dt>
              <dd className="font-mono text-2xl text-ink">{status === "ready" ? count : "—"}</dd>
            </div>
            <div>
              <dt className="font-mono text-xs uppercase tracking-widest text-ink/50">Diseases Screened</dt>
              <dd className="font-mono text-2xl text-ink">2</dd>
            </div>
          </dl>
        </div>
      </section>

      {/* Listings ledger */}
      <PageContainer>
        <div id="listings" className="flex items-baseline justify-between mb-4 scroll-mt-6">
          <h2 className="font-display text-2xl text-ink">
            {hasActiveFilters ? "Filtered Listings" : "Active Listings"}
          </h2>
          <span className="font-mono text-xs text-ink/50 uppercase tracking-widest">
            {status === "ready" ? `${count} listed` : ""}
          </span>
        </div>

        <ListingFilters params={searchParams} onChange={updateParams} />

        {status === "loading" && (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
              <ListingCardSkeleton key={i} />
            ))}
          </div>
        )}

        {status === "error" && <ErrorState onRetry={load} />}

        {status === "ready" && listings.length === 0 && (
          <EmptyState
            title={hasActiveFilters ? "No listings match these filters." : "No active listings yet."}
            description={
              hasActiveFilters
                ? "Try widening your search or clearing a filter."
                : "Sellers: your listing appears here once an admin approves it."
            }
          />
        )}

        {status === "ready" && listings.length > 0 && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
              {listings.map((l) => (
                <ListingCard key={l.id} listing={l} />
              ))}
            </div>

            {(hasNext || hasPrev) && (
              <div className="flex justify-between items-center mt-6">
                <Button variant="secondary" size="compact" disabled={!hasPrev} onClick={() => changePage(-1)}>
                  &larr; Previous
                </Button>
                <Button variant="secondary" size="compact" disabled={!hasNext} onClick={() => changePage(1)}>
                  Next &rarr;
                </Button>
              </div>
            )}
          </>
        )}
      </PageContainer>
    </div>
  );
}
