import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../../api/client";
import Header from "../../components/layout/Header";
import PageContainer from "../../components/layout/PageContainer";
import Panel from "../../components/ui/Panel";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import ErrorState from "../../components/ui/ErrorState";
import { SkeletonBlock } from "../../components/ui/Skeleton";
import SaveVetButton from "../../components/domain/SaveVetButton";
import { formatCurrency } from "../../utils/formatCurrency";
import { usePageTitle } from "../../hooks/usePageTitle";

const SORT_OPTIONS = [
  { value: "-rating_average", label: "Highest Rated" },
  { value: "consultation_fee", label: "Lowest Fee" },
  { value: "-consultation_fee", label: "Highest Fee" },
];

export default function VetDirectory() {
  usePageTitle("Find a vet");
  const [vets, setVets] = useState([]);
  const [search, setSearch] = useState("");
  const [ordering, setOrdering] = useState("-rating_average");
  const [status, setStatus] = useState("loading");

  const load = (query = "", sort = ordering) => {
    setStatus("loading");
    const params = { ordering: sort };
    if (query) params.search = query;
    client
      .get("/vet/vets/", { params })
      .then(({ data }) => {
        setVets(data.results ?? data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(() => load(), []);

  const handleSearch = (e) => {
    e.preventDefault();
    load(search, ordering);
  };

  const handleSortChange = (e) => {
    const value = e.target.value;
    setOrdering(value);
    load(search, value);
  };

  const setVetSaved = (vetId, saved) => {
    setVets((prev) => prev.map((v) => (v.id === vetId ? { ...v, is_saved: saved } : v)));
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer>
        <div className="mb-8">
          <Link to="/health" className="text-sm text-ink/50 hover:text-ink">
            ← Health Center
          </Link>
          <h1 className="font-display text-3xl text-ink mt-2">Book a Veterinarian</h1>
          <p className="text-ink/60 mt-1">Browse verified vets. You can view profiles and availability without logging in.</p>
        </div>

        <form onSubmit={handleSearch} className="flex flex-wrap gap-2 mb-8">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by specialization or location"
            className="flex-1 min-w-[200px] max-w-md border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink"
          />
          <Button type="submit" variant="secondary" size="compact">
            Search
          </Button>
          <select
            value={ordering}
            onChange={handleSortChange}
            aria-label="Sort vets"
            className="border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink"
          >
            {SORT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                Sort: {opt.label}
              </option>
            ))}
          </select>
        </form>

        {status === "loading" && (
          <div className="grid md:grid-cols-3 gap-6">
            {[1, 2, 3].map((i) => (
              <Panel key={i} className="space-y-3">
                <SkeletonBlock className="h-5 w-2/3" />
                <SkeletonBlock className="h-3 w-1/2" />
                <SkeletonBlock className="h-8 w-24" />
              </Panel>
            ))}
          </div>
        )}

        {status === "error" && <ErrorState onRetry={() => load(search)} />}

        {status === "ready" && vets.length === 0 && (
          <EmptyState title="No vets found" description="Try a different search, or check back soon." />
        )}

        {status === "ready" && vets.length > 0 && (
          <div className="grid md:grid-cols-3 gap-6">
            {vets.map((vet) => (
              <Panel key={vet.id} className="flex flex-col">
                <div className="flex-1">
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="font-display text-lg text-ink">Dr. {vet.full_name}</h2>
                    <SaveVetButton
                      vetId={vet.id}
                      isSaved={vet.is_saved}
                      onChange={(saved) => setVetSaved(vet.id, saved)}
                    />
                  </div>
                  <p className="text-sm text-ink/60 mt-1">{vet.specialization || "General livestock care"}</p>
                  <p className="text-xs text-ink/40 mt-1">{vet.location || "Location not specified"}</p>
                  <div className="flex items-center gap-3 mt-3 text-xs">
                    <span className="font-mono text-ink/70">
                      ★ {Number(vet.rating_average).toFixed(1)} ({vet.rating_count})
                    </span>
                    <span className="font-mono text-ink/70">{formatCurrency(vet.consultation_fee)} / consult</span>
                  </div>
                </div>
                <Link to={`/health/vets/${vet.id}`} className="mt-5">
                  <Button size="compact" className="w-full">
                    View & Book
                  </Button>
                </Link>
              </Panel>
            ))}
          </div>
        )}
      </PageContainer>
    </div>
  );
}
