import { useEffect, useRef, useState } from "react";

const WS_BASE = import.meta.env.VITE_WS_URL || "ws://localhost:8000";

/**
 * Connects to the personal notification stream (config/routing.py already
 * routes ws/notifications/ to NotificationConsumer — this was fully built
 * server-side but had no frontend consumer before this sprint).
 * Only connects when a user is logged in.
 */
export function useNotificationSocket(isAuthenticated, onNotification) {
  const [connected, setConnected] = useState(false);
  const socketRef = useRef(null);

  useEffect(() => {
    if (!isAuthenticated) return;
    const token = localStorage.getItem("access_token");
    if (!token) return;

    const socket = new WebSocket(`${WS_BASE}/ws/notifications/?token=${token}`);
    socketRef.current = socket;

    socket.onopen = () => setConnected(true);
    socket.onclose = () => setConnected(false);
    socket.onmessage = (event) => onNotification(JSON.parse(event.data));

    return () => socket.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAuthenticated]);

  return { connected };
}
