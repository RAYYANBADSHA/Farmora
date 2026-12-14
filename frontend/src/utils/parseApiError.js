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

/**
 * Splits a DRF 400 response into per-field messages ({ phone_number: "…" })
 * so each can sit under its own input, plus `general` for anything not tied
 * to a field the form shows (non_field_errors, detail, unknown keys).
 */
export function parseFieldErrors(err, knownFields, fallback = "Something went wrong. Please try again.") {
  const data = err?.response?.data;
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    return { fields: {}, general: parseApiError(err, fallback) };
  }
  const fields = {};
  const rest = [];
  Object.entries(data).forEach(([key, value]) => {
    const message = Array.isArray(value) ? value.flat().join(" ") : typeof value === "string" ? value : "";
    if (knownFields.includes(key) && message) fields[key] = message;
    else if (message) rest.push(message);
  });
  const general = rest.join(" ") || (Object.keys(fields).length ? "Please fix the highlighted fields." : fallback);
  return { fields, general };
}
