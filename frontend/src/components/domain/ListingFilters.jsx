import { useState, useEffect } from "react";
import { CityOptions } from "./CitySelect";
import { useCities } from "../../hooks/useCities";
import { useI18n } from "../../i18n/context";

const ANIMAL_TYPES = ["", "COW", "GOAT", "SHEEP", "CAMEL", "BUFFALO", "OTHER"];
const PURPOSES = ["", "DAIRY", "MEAT", "BREEDING", "QURBANI"];
const LISTING_MODES = ["", "FIXED", "AUCTION"];
// "" = the API's default order: live featured listings first, then newest.
const SORT_OPTIONS = [
  { value: "", label: "sort.recommended" },
  { value: "-created_at", label: "sort.newest" },
  { value: "starting_price", label: "sort.priceLow" },
  { value: "-starting_price", label: "sort.priceHigh" },
  { value: "auction_deadline", label: "sort.ending" },
  { value: "-seller__rating_average", label: "sort.topRated" },
];

const fieldClass = "border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink";

/**
 * Reads/writes directly to URL search params (via props from the parent),
 * so filters are shareable/bookmarkable and there's a single source of
 * truth instead of duplicating filter state in two places.
 */
export default function ListingFilters({ params, onChange }) {
  const cities = useCities();
  const { t } = useI18n();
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

  // Location/Min/Max Price commit on blur (clicking away), but a lot of
  // people type a value and hit Enter instead of clicking elsewhere — with
  // only onBlur wired up, Enter did nothing since these inputs aren't
  // inside a <form>. This commits the value immediately on Enter too.
  const commitOnEnter = (key) => (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    onChange({ [key]: e.target.value || null });
    e.target.blur();
  };

  return (
    <div className="border border-line bg-paper-raised p-4 mb-6 space-y-3">
      <input
        type="text"
        placeholder={t("filters.search")}
        value={searchText}
        onChange={(e) => setSearchText(e.target.value)}
        className={`${fieldClass} w-full`}
      />

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-2">
        <select value={params.get("animal_type") || ""} onChange={set("animal_type")} className={fieldClass}>
          {ANIMAL_TYPES.map((a) => <option key={a} value={a}>{a ? t(`animal.${a}`) : t("filters.anyAnimal")}</option>)}
        </select>
        <select value={params.get("purpose") || ""} onChange={set("purpose")} className={fieldClass}>
          {PURPOSES.map((p) => <option key={p} value={p}>{p ? t(`purpose.${p}`) : t("filters.anyPurpose")}</option>)}
        </select>
        <select value={params.get("listing_mode") || ""} onChange={set("listing_mode")} className={fieldClass}>
          {LISTING_MODES.map((m) => (
            <option key={m} value={m}>{m === "FIXED" ? t("filters.fixed") : m === "AUCTION" ? t("filters.auction") : t("filters.anyType")}</option>
          ))}
        </select>
        <select value={params.get("city") || ""} onChange={set("city")} className={fieldClass}>
          <CityOptions data={cities} emptyLabel={t("filters.allCities")} />
        </select>
        <input
          type="number"
          placeholder={t("filters.minPrice")}
          defaultValue={params.get("price_min") || ""}
          onBlur={set("price_min")}
          onKeyDown={commitOnEnter("price_min")}
          className={fieldClass}
        />
        <input
          type="number"
          placeholder={t("filters.maxPrice")}
          defaultValue={params.get("price_max") || ""}
          onBlur={set("price_max")}
          onKeyDown={commitOnEnter("price_max")}
          className={fieldClass}
        />
      </div>

      <div className="flex justify-between items-center pt-1">
        <select
          value={params.get("ordering") || ""}
          onChange={set("ordering")}
          className={`${fieldClass} font-mono text-xs`}
        >
          {SORT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{t(o.label)}</option>)}
        </select>
        <button
          type="button"
          onClick={() => {
            setSearchText("");
            onChange({
              search: null, animal_type: null, purpose: null, listing_mode: null,
              city: null, location: null, price_min: null, price_max: null, ordering: null, page: null,
            });
          }}
          className="text-xs text-ink/50 hover:text-clay"
        >
          {t("filters.clear")}
        </button>
      </div>
    </div>
  );
}
