import axios from "axios";

// In production the API is served from the same domain as the app ("/api",
// proxied by Nginx); in development it's the separate Django server.
const BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000/api";

// Scheme + host of the backend, for backend-relative URLs the API hands
// back (e.g. the dev mock payment gateway page). Resolves "/api" against
// the current page.
export const API_ORIGIN = new URL(BASE_URL, window.location.origin).origin;

// WebSockets live on the same host as the API: ws:// next to http://,
// wss:// next to https://. VITE_WS_URL overrides it if they ever differ.
export const WS_BASE = import.meta.env.VITE_WS_URL || API_ORIGIN.replace(/^http/, "ws");

const client = axios.create({ baseURL: BASE_URL });

client.interceptors.request.use((config) => {
  const access = localStorage.getItem("access_token");
  if (access) config.headers.Authorization = `Bearer ${access}`;
  return config;
});

// One refresh at a time. Refresh tokens rotate (each use blacklists the old
// one), so when several requests hit a 401 together — e.g. a page firing 3
// fetches after the access token expired — they must all wait on the same
// refresh. Firing one each would spend the refresh token on the first and
// log the user out on the rest.
let refreshInFlight = null;

function refreshAccessToken() {
  if (!refreshInFlight) {
    const refresh = localStorage.getItem("refresh_token");
    refreshInFlight = axios
      .post(`${BASE_URL}/auth/login/refresh/`, { refresh })
      .then(({ data }) => {
        localStorage.setItem("access_token", data.access);
        if (data.refresh) localStorage.setItem("refresh_token", data.refresh);
        return data.access;
      })
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

// Auto-refresh the access token once on a 401, then retry the original request.
client.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry && localStorage.getItem("refresh_token")) {
      original._retry = true;
      try {
        const access = await refreshAccessToken();
        original.headers.Authorization = `Bearer ${access}`;
        return client(original);
      } catch {
        localStorage.removeItem("access_token");
        localStorage.removeItem("refresh_token");
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export default client;
