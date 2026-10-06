/**
 * Turns a DRF error response into a human-readable string.
 * Was duplicated verbatim in Login/Register/CreateListing/ListingDetail —
 * centralizing here means a future improvement (e.g. field-level errors
 * instead of one flat string) only needs to change in one place.
 */
export function parseApiError(err, fallback = "Something went wrong. Please try again.") {
  const data = err?.response?.data;
  if (!data) return fallback;
  if (typeof data === "string") return data;
  if (data.detail) return Array.isArray(data.detail) ? data.detail.join(" ") : data.detail;
  return Object.values(data).flat().join(" ") || fallback;
}
