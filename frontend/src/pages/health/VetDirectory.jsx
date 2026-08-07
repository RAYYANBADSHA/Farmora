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
import { formatCurrency } from "../../utils/formatCurrency";

export default function VetDirectory() {
  const [vets, setVets] = useState([]);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("loading");

  const load = (query = "") => {
    setStatus("loading");
    client
      .get("/vet/vets/", { params: query ? { search: query } : {} })
      .then(({ data }) => {
        setVets(data.results ?? data);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(() => load(), []);

  const handleSearch = (e) => {
    e.preventDefault();
    load(search);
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

        <form onSubmit={handleSearch} className="flex gap-2 mb-8 max-w-md">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by specialization or location"
            className="flex-1 border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink"
          />
          <Button type="submit" variant="secondary" size="compact">
            Search
          </Button>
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
                  <h2 className="font-display text-lg text-ink">Dr. {vet.full_name}</h2>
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
