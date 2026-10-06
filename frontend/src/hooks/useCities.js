import { useEffect, useState } from "react";
import client from "../api/client";

// Fetched once per page load and shared — the list never changes at runtime.
let citiesPromise = null;
function loadCities() {
  if (!citiesPromise) {
    citiesPromise = client.get("/listings/cities/").then(({ data }) => data).catch((err) => {
      citiesPromise = null;
      throw err;
    });
  }
  return citiesPromise;
}

/** {provinces: {Province: [City…]}, other: "Other"} once loaded, else null. */
export function useCities() {
  const [data, setData] = useState(null);
  useEffect(() => {
    loadCities().then(setData).catch(() => {});
  }, []);
  return data;
}
