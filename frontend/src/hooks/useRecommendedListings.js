import { useEffect, useState } from "react";
import client from "../api/client";
import { useAuth } from "../context/AuthContext";

/**
 * Recommended listings used to render as their own section above the main
 * grid. That made it look like two separate, competing lists — buyers
 * couldn't tell whether a listing they were also seeing in the general
 * grid below "counted" as recommended for them, and it wasn't obvious
 * these were the same underlying listings.
 *
 * Now recommendations are blended directly into the main listings grid
 * (see Home.jsx): same cards, same grid, just placed first, with a small
 * "Recommended" tag on the ones that were personalized — a single list
 * instead of two.
 *
 * Only enabled on the default, unfiltered, first page — recommendations
 * aren't filterable/paginated server-side, so "first" only makes sense
 * when we're looking at the same unfiltered view they were computed for.
 */
export function useRecommendedListings({ enabled }) {
  const { user } = useAuth();
  const [recommendations, setRecommendations] = useState([]);

  useEffect(() => {
    if (!user || !enabled) {
      setRecommendations([]);
      return;
    }
    let cancelled = false;
    client
      .get("/recommendations/", { params: { limit: 6 } })
      .then(({ data }) => {
        if (!cancelled) setRecommendations(data);
      })
      .catch(() => {
        if (!cancelled) setRecommendations([]);
      });
    return () => {
      cancelled = true;
    };
  }, [user, enabled]);

  return recommendations;
}
