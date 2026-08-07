import { useEffect, useRef, useState } from "react";

const WS_BASE = import.meta.env.VITE_WS_URL || "ws://localhost:8000";
const MAX_RECONNECT_DELAY_MS = 10000;
const STABLE_CONNECTION_MS = 3000; // must stay open this long before we consider it "healthy" and reset backoff

/**
 * Connects to a conversation's live chat channel. Reconnects automatically
 * on drop, with exponential backoff that only resets once a connection has
 * proven stable.
 *
 * Guards every callback with an `isCurrent` flag scoped to this specific
 * effect run. This matters more than it looks: calling socket.close() does
 * NOT close the connection instantly — there's a brief window where an
 * already-in-flight message can still fire onmessage on the OLD socket
 * after a newer effect (e.g. the user switched to a different
 * conversation) has already started. Without this guard, that stray
 * message gets delivered into whatever conversation is active NOW, not
 * the one it actually belongs to — a real cross-conversation leak this
 * project hit.
 *
 * onReconnect fires after a successful reconnect (not the first connect)
 * so the caller can resync anything that may have been missed while
 * disconnected.
 */
export function useConversationSocket(conversationId, onMessage, onReconnect) {
  const [connected, setConnected] = useState(false);
  const socketRef = useRef(null);
  const reconnectAttempt = useRef(0);
  const reconnectTimer = useRef(null);
  const stableTimer = useRef(null);

  useEffect(() => {
    if (!conversationId) return;

    let isCurrent = true; // flipped false in cleanup; every callback checks this first
    let hasConnectedBefore = false;

    const connect = () => {
      if (!isCurrent) return;
      const token = localStorage.getItem("access_token");
      const socket = new WebSocket(`${WS_BASE}/ws/conversation/${conversationId}/${token ? `?token=${token}` : ""}`);
      socketRef.current = socket;

      socket.onopen = () => {
        if (!isCurrent) return;
        setConnected(true);
        if (hasConnectedBefore) onReconnect?.();
        hasConnectedBefore = true;

        clearTimeout(stableTimer.current);
        stableTimer.current = setTimeout(() => {
          if (isCurrent) reconnectAttempt.current = 0;
        }, STABLE_CONNECTION_MS);
      };

      socket.onmessage = (event) => {
        if (!isCurrent) return; // the critical guard — see comment above
        onMessage(JSON.parse(event.data));
      };

      socket.onclose = () => {
        if (!isCurrent) return;
        setConnected(false);
        clearTimeout(stableTimer.current);

        const delay = Math.min(1000 * 2 ** reconnectAttempt.current, MAX_RECONNECT_DELAY_MS);
        reconnectAttempt.current += 1;
        reconnectTimer.current = setTimeout(connect, delay);
      };
    };

    connect();

    return () => {
      isCurrent = false;
      clearTimeout(reconnectTimer.current);
      clearTimeout(stableTimer.current);
      socketRef.current?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  return { connected };
}
