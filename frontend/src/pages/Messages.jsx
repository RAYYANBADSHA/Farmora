import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useConversationSocket } from "../hooks/useConversationSocket";
import Header from "../components/layout/Header";
import EmptyState from "../components/ui/EmptyState";
import ErrorState from "../components/ui/ErrorState";

const CONVERSATIONS_REFRESH_MIN_INTERVAL_MS = 2000;
const NEAR_BOTTOM_THRESHOLD_PX = 120;

function formatDateLabel(isoString) {
  const date = new Date(isoString);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);

  if (date.toDateString() === today.toDateString()) return "Today";
  if (date.toDateString() === yesterday.toDateString()) return "Yesterday";
  return date.toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" });
}

export default function Messages() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeId = searchParams.get("c");

  const [conversations, setConversations] = useState([]);
  const [listStatus, setListStatus] = useState("loading");
  const [messages, setMessages] = useState([]);
  const [threadStatus, setThreadStatus] = useState("idle");
  const [draft, setDraft] = useState("");
  const [hasNewBelow, setHasNewBelow] = useState(false); // WhatsApp-style "new messages" indicator when scrolled up
  const bottomRef = useRef(null);
  const scrollContainerRef = useRef(null);
  const lastConversationsRefresh = useRef(0);
  const lastMessageId = useRef(null);
  const isNearBottomRef = useRef(true);

  const loadConversations = ({ force = false } = {}) => {
    const now = Date.now();
    if (!force && now - lastConversationsRefresh.current < CONVERSATIONS_REFRESH_MIN_INTERVAL_MS) return;
    lastConversationsRefresh.current = now;

    setListStatus((prev) => (prev === "ready" ? prev : "loading"));
    return client
      .get("/messaging/conversations/")
      .then(({ data }) => {
        setConversations(data.results ?? data);
        setListStatus("ready");
      })
      .catch(() => setListStatus("error"));
  };

  useEffect(() => {
    loadConversations({ force: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const hasAutoSelected = useRef(false);
  useEffect(() => {
    // Auto-opening a conversation on load is a desktop convenience (there's
    // room to show the list AND a thread side by side). On mobile, where
    // only one panel fits, real chat apps (WhatsApp Web, Messenger) always
    // show the list first and let you choose — auto-jumping into a thread
    // would skip that entirely. Also only fires once: without the ref
    // guard, clicking "Back" (which clears activeId) would immediately
    // re-trigger this and make the back button do nothing.
    const isDesktop = typeof window !== "undefined" && window.matchMedia("(min-width: 768px)").matches;
    if (!activeId && conversations.length > 0 && !hasAutoSelected.current && isDesktop) {
      hasAutoSelected.current = true;
      setSearchParams({ c: conversations[0].id }, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId, conversations]);

  const loadThread = () => {
    if (!activeId) return;
    lastMessageId.current = null;
    isNearBottomRef.current = true;
    setThreadStatus("loading");
    client
      .get(`/messaging/conversations/${activeId}/messages/`)
      .then(({ data }) => {
        setMessages(data.results ?? data);
        setThreadStatus("ready");
        // Opening a thread marks its messages read server-side immediately
        // (see MessageListCreateView.get_queryset). Reflect that in the UI
        // right away instead of waiting for the next poll/focus/socket
        // event to notice — that delay was the "takes a while to clear"
        // behavior reported.
        setConversations((prev) => prev.map((c) => (c.id === activeId ? { ...c, unread_count: 0 } : c)));
        window.dispatchEvent(new CustomEvent("farmora:messages-read"));
      })
      .catch(() => setThreadStatus("error"));
  };

  useEffect(loadThread, [activeId]);

  const resyncThread = () => {
    if (!activeId) return;
    client
      .get(`/messaging/conversations/${activeId}/messages/`)
      .then(({ data }) => {
        const fetched = data.results ?? data;
        setMessages((prev) => {
          const known = new Set(prev.map((m) => m.id));
          const merged = [...prev, ...fetched.filter((m) => !known.has(m.id))];
          return merged.sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
        });
      })
      .catch(() => {});
  };

  useEffect(() => {
    const handleFocus = () => {
      resyncThread();
      loadConversations({ force: true });
    };
    window.addEventListener("focus", handleFocus);
    return () => window.removeEventListener("focus", handleFocus);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId]);

  useEffect(() => {
    if (!activeId) return;
    const interval = setInterval(resyncThread, 5000);
    return () => clearInterval(interval);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId]);

  const scrollToBottom = (behavior = "smooth") => {
    bottomRef.current?.scrollIntoView({ behavior });
    setHasNewBelow(false);
  };

  // WhatsApp-style scroll behavior: only force-scroll to the bottom when a
  // new message arrives if the reader was already down there, or if it's
  // their own message they just sent. If they've scrolled up to read
  // history, a new message no longer yanks them back down — it shows a
  // small "new messages" indicator instead, same as every real chat app.
  useEffect(() => {
    const latest = messages[messages.length - 1] ?? null;
    if (!latest || latest.id === lastMessageId.current) return;

    const isFirstLoadOfThread = lastMessageId.current === null;
    const isOwnMessage = latest.sender_username === user?.username;
    lastMessageId.current = latest.id;

    if (isFirstLoadOfThread || isOwnMessage || isNearBottomRef.current) {
      scrollToBottom(isFirstLoadOfThread ? "auto" : "smooth");
    } else {
      setHasNewBelow(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages]);

  const handleScroll = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    isNearBottomRef.current = distanceFromBottom < NEAR_BOTTOM_THRESHOLD_PX;
    if (isNearBottomRef.current) setHasNewBelow(false);
  };

  // A message can arrive two ways (our own POST response, and the
  // WebSocket echo) and dedup handles that — but it's also a second,
  // independent safety check against ever showing a message that doesn't
  // actually belong to the conversation currently open, on top of the fix
  // in useConversationSocket itself.
  const appendMessage = (msg) => {
    if (msg.conversation && msg.conversation !== activeId) return;
    setMessages((prev) => (prev.some((m) => m.id === msg.id) ? prev : [...prev, msg]));
    loadConversations();
  };

  const markMessagesReadLocally = (messageIds) => {
    const idSet = new Set(messageIds);
    setMessages((prev) => prev.map((m) => (idSet.has(m.id) ? { ...m, is_read: true } : m)));
  };

  useConversationSocket(
    activeId,
    (msg) => {
      if (msg.event === "MESSAGES_READ") {
        if (msg.conversation === activeId) markMessagesReadLocally(msg.message_ids);
        return;
      }
      appendMessage(msg);
    },
    () => resyncThread()
  );

  const sendMessage = async (e) => {
    e.preventDefault();
    if (!draft.trim()) return;
    const body = draft;
    setDraft("");
    try {
      const { data } = await client.post(`/messaging/conversations/${activeId}/messages/`, { body });
      appendMessage(data);
    } catch {
      setDraft(body);
    }
  };

  const activeConversation = conversations.find((c) => c.id === activeId);

  return (
    <div className="h-screen flex flex-col bg-paper overflow-hidden">
      <Header />
      <div className="flex-1 min-h-0 max-w-6xl mx-auto px-6 py-6 grid md:grid-cols-[280px_1fr] gap-6 w-full">
        <aside className={`${activeId ? "hidden md:block" : "block"} min-h-0 border border-line bg-paper-raised overflow-y-auto`}>
          {listStatus === "loading" && conversations.length === 0 && <p className="p-4 text-sm text-ink/40">Loading…</p>}
          {listStatus === "error" && <ErrorState onRetry={() => loadConversations({ force: true })} />}
          {listStatus === "ready" && conversations.length === 0 && (
            <p className="p-4 text-sm text-ink/40">No conversations yet.</p>
          )}
          {conversations.map((c) => (
            <button
              key={c.id}
              onClick={() => setSearchParams({ c: c.id })}
              className={`w-full text-left px-4 py-3 border-b border-line text-sm transition ${
                c.id === activeId ? "bg-paper" : "hover:bg-paper"
              }`}
            >
              <div className="flex justify-between items-baseline">
                <span className="font-medium text-ink truncate">{c.listing_title}</span>
                {c.unread_count > 0 && (
                  <span className="bg-clay text-paper text-[10px] rounded-full w-4 h-4 flex items-center justify-center shrink-0">
                    {c.unread_count}
                  </span>
                )}
              </div>
              <p className="text-ink/50 text-xs truncate">
                {user?.id === c.buyer ? c.seller_username : c.buyer_username}
              </p>
              {c.last_message && <p className="text-ink/40 text-xs truncate mt-0.5">{c.last_message.body}</p>}
            </button>
          ))}
        </aside>

        <div className={`${activeId ? "block" : "hidden md:block"} min-h-0 border border-line bg-paper-raised flex flex-col relative`}>
          {!activeId ? (
            <div className="flex-1 flex items-center justify-center">
              <EmptyState title="Select a conversation" description="Choose a thread from the left to view messages." />
            </div>
          ) : (
            <>
              <div className="border-b border-line px-4 py-3 flex items-center gap-3">
                <button
                  onClick={() => setSearchParams({})}
                  aria-label="Back to conversations"
                  className="md:hidden text-ink/60 hover:text-ink"
                >
                  &larr;
                </button>
                <p className="font-medium text-ink">{activeConversation?.listing_title}</p>
              </div>

              <div
                ref={scrollContainerRef}
                onScroll={handleScroll}
                className="flex-1 overflow-y-auto px-4 py-3"
                aria-live="polite"
              >
                {threadStatus === "loading" && <p className="text-sm text-ink/40">Loading…</p>}
                {threadStatus === "error" && <ErrorState onRetry={loadThread} />}
                {threadStatus === "ready" &&
                  messages.map((m, i) => {
                    const prev = messages[i - 1];
                    const next = messages[i + 1];
                    const isOwn = m.sender_username === user?.username;
                    const sameDay = (a, b) => a && new Date(a).toDateString() === new Date(b).toDateString();
                    const withinGroupingWindow = (a, b) => Math.abs(new Date(a) - new Date(b)) < 5 * 60 * 1000;

                    const isNewDay = !sameDay(prev?.created_at, m.created_at);
                    const groupedWithPrev =
                      prev && prev.sender_username === m.sender_username && !isNewDay && withinGroupingWindow(prev.created_at, m.created_at);
                    const groupedWithNext =
                      next && next.sender_username === m.sender_username && sameDay(m.created_at, next.created_at) && withinGroupingWindow(m.created_at, next.created_at);

                    return (
                      <div key={m.id}>
                        {isNewDay && (
                          <p className="text-center text-[11px] text-ink/40 font-mono uppercase tracking-wide my-3">
                            {formatDateLabel(m.created_at)}
                          </p>
                        )}
                        <div
                          className={`max-w-[75%] px-3 py-2 text-sm ${groupedWithPrev ? "mt-0.5" : "mt-2"} ${
                            isOwn ? "ml-auto bg-ink text-paper" : "bg-paper border border-line text-ink"
                          }`}
                        >
                          {m.body}
                        </div>
                        {!groupedWithNext && (
                          <p className={`text-[10px] text-ink/40 font-mono mt-0.5 ${isOwn ? "text-right" : "text-left"}`}>
                            {new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                            {isOwn && <span>{m.is_read ? " · Read" : " · Sent"}</span>}
                          </p>
                        )}
                      </div>
                    );
                  })}
                <div ref={bottomRef} />
              </div>

              {hasNewBelow && (
                <button
                  onClick={() => scrollToBottom()}
                  className="absolute bottom-20 left-1/2 -translate-x-1/2 bg-ink text-paper text-xs px-3 py-1.5 shadow-float"
                >
                  New messages ↓
                </button>
              )}

              <form onSubmit={sendMessage} className="border-t border-line p-3 flex gap-2">
                <input
                  type="text"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="Type a message…"
                  aria-label="Message"
                  className="flex-1 border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink"
                />
                <button type="submit" className="bg-ink text-paper px-4 text-sm font-medium hover:bg-forest transition">
                  Send
                </button>
              </form>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
