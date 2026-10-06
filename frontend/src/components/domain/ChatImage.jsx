import { useEffect, useState } from "react";
import client from "../../api/client";

/**
 * A chat photo. These are private (only the two participants may fetch
 * them), so the file comes through the authenticated API client as a blob
 * rather than a plain <img src> that couldn't carry the login token.
 */
export default function ChatImage({ messageId }) {
  const [src, setSrc] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let url = null;
    let cancelled = false;
    client
      .get(`/messaging/messages/${messageId}/image/`, { responseType: "blob" })
      .then(({ data }) => {
        if (cancelled) return;
        url = URL.createObjectURL(data);
        setSrc(url);
      })
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [messageId]);

  if (failed) return <p className="text-xs opacity-70">Photo unavailable</p>;
  if (!src) return <div className="w-48 h-36 bg-line/40 animate-pulse" />;
  return (
    <a href={src} target="_blank" rel="noreferrer">
      <img src={src} alt="Shared photo" className="max-w-full max-h-72 object-contain" />
    </a>
  );
}
