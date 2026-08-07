import { useState, useEffect } from "react";

const ANIMAL_TYPES = ["", "COW", "GOAT", "SHEEP", "CAMEL", "BUFFALO", "OTHER"];
const PURPOSES = ["", "DAIRY", "MEAT", "BREEDING", "QURBANI"];
const LISTING_MODES = ["", "FIXED", "AUCTION"];
const SORT_OPTIONS = [
  { value: "-created_at", label: "Newest" },
  { value: "starting_price", label: "Price: Low to High" },
  { value: "-starting_price", label: "Price: High to Low" },
  { value: "auction_deadline", label: "Auction Ending Soonest" },
  { value: "-seller__rating_average", label: "Top Rated Sellers" },
];

const fieldClass = "border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink";

/**
 * Reads/writes directly to URL search params (via props from the parent),
 * so filters are shareable/bookmarkable and there's a single source of
 * truth instead of duplicating filter state in two places.
 */
export default function ListingFilters({ params, onChange }) {
  const [searchText, setSearchText] = useState(params.get("search") || "");

  // Debounce free-text search so we're not firing a request on every keystroke.
  useEffect(() => {
    const handle = setTimeout(() => {
      if (searchText !== (params.get("search") || "")) {
        onChange({ search: searchText || null });
      }
    }, 350);
    return () => clearTimeout(handle);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchText]);

  const set = (key) => (e) => onChange({ [key]: e.target.value || null });

  return (
    <div className="border border-line bg-paper-raised p-4 mb-6 space-y-3">
      <input
        type="text"
        placeholder="Search by title, breed, or description…"
        value={searchText}
        onChange={(e) => setSearchText(e.target.value)}
        className={`${fieldClass} w-full`}
      />

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-2">
        <select value={params.get("animal_type") || ""} onChange={set("animal_type")} className={fieldClass}>
          {ANIMAL_TYPES.map((t) => <option key={t} value={t}>{t || "Any Animal"}</option>)}
        </select>
        <select value={params.get("purpose") || ""} onChange={set("purpose")} className={fieldClass}>
          {PURPOSES.map((p) => <option key={p} value={p}>{p || "Any Purpose"}</option>)}
        </select>
        <select value={params.get("listing_mode") || ""} onChange={set("listing_mode")} className={fieldClass}>
          {LISTING_MODES.map((m) => (
            <option key={m} value={m}>{m === "FIXED" ? "Fixed Price" : m === "AUCTION" ? "Auction" : "Any Type"}</option>
          ))}
        </select>
        <input
          type="text"
          placeholder="Location"
          defaultValue={params.get("location") || ""}
          onBlur={set("location")}
          className={fieldClass}
        />
        <input
          type="number"
          placeholder="Min Price"
          defaultValue={params.get("price_min") || ""}
          onBlur={set("price_min")}
          className={fieldClass}
        />
        <input
          type="number"
          placeholder="Max Price"
          defaultValue={params.get("price_max") || ""}
          onBlur={set("price_max")}
          className={fieldClass}
        />
      </div>

      <div className="flex justify-between items-center pt-1">
        <select
          value={params.get("ordering") || "-created_at"}
          onChange={set("ordering")}
          className={`${fieldClass} font-mono text-xs`}
        >
          {SORT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <button
          type="button"
          onClick={() => {
            setSearchText("");
            onChange({
              search: null, animal_type: null, purpose: null, listing_mode: null,
              location: null, price_min: null, price_max: null, ordering: null, page: null,
            });
          }}
          className="text-xs text-ink/50 hover:text-clay"
        >
          Clear Filters
        </button>
      </div>
    </div>
  );
}
