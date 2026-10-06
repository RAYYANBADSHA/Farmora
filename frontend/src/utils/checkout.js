import client, { API_ORIGIN } from "../api/client";

/**
 * Sends the browser to the payment gateway using the instruction returned
 * by the backend's checkout endpoints ({method, url, fields}). POST
 * instructions (JazzCash hosted checkout) are submitted as a hidden form;
 * REDIRECT instructions (the dev-only mock gateway) are a plain navigation.
 * The mock gateway's url is a backend path, so it is resolved against the
 * API origin rather than the frontend's own.
 */
export function goToCheckout(checkout) {
  const url = checkout.url.startsWith("/") ? `${API_ORIGIN}${checkout.url}` : checkout.url;

  if (checkout.method === "POST") {
    const form = document.createElement("form");
    form.method = "POST";
    form.action = url;
    Object.entries(checkout.fields || {}).forEach(([name, value]) => {
      const input = document.createElement("input");
      input.type = "hidden";
      input.name = name;
      input.value = value;
      form.appendChild(input);
    });
    document.body.appendChild(form);
    form.submit();
    return;
  }

  window.location.assign(url);
}

/**
 * Opens a file served by an authenticated endpoint (prescriptions, symptom
 * photos). A plain <a href> can't carry the JWT header, so the file is
 * fetched through the API client and saved from a blob URL instead (a
 * download, not window.open, which popup blockers stop after an await).
 */
export async function downloadProtectedFile(path, filename) {
  const { data } = await client.get(path, { responseType: "blob" });
  const blobUrl = URL.createObjectURL(data);
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
}
