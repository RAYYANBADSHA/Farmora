import { useEffect, useRef, useState } from "react";

const WS_BASE = import.meta.env.VITE_WS_URL || "ws://localhost:8000";

export function useAuctionSocket(listingId, onMessage) {
  const [connected, setConnected] = useState(false);
  const socketRef = useRef(null);

  useEffect(() => {
    if (!listingId) return;
    const token = localStorage.getItem("access_token");
    const url = `${WS_BASE}/ws/auction/${listingId}/${token ? `?token=${token}` : ""}`;
    const socket = new WebSocket(url);
    socketRef.current = socket;

    socket.onopen = () => setConnected(true);
    socket.onclose = () => setConnected(false);
    socket.onmessage = (event) => onMessage(JSON.parse(event.data));

    return () => socket.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listingId]);

  return { connected };
}
