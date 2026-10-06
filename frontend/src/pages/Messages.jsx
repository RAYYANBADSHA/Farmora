import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useConversationSocket } from "../hooks/useConversationSocket";
import ChatImage from "../components/domain/ChatImage";
import { parseApiError } from "../utils/parseApiError";
import { formatCurrency } from "../utils/formatCurrency";
import Header from "../components/layout/Header";
import EmptyState from "../components/ui/EmptyState";
import ErrorState from "../components/ui/ErrorState";
import { usePageTitle } from "../hooks/usePageTitle";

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
  usePageTitle("Messages");
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeId = searchParams.get("c");

  const [conversations, setConversations] = useState([]);
  const [listStatus, setListStatus] = useState("loading");
  const [messages, setMessages] = useState([]);
  const [threadStatus, setThreadStatus] = useState("idle");
  const [draft, setDraft] = useState("");
  const [photo, setPhoto] = useState(null);
  const [sendError, setSendError] = useState("");
  const [hasMore, setHasMore] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const photoInputRef = useRef(null);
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
        setHasMore(Boolean(data.has_more));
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

  // "Load older messages" — prepends the previous page and keeps the view
  // anchored on the message the reader was looking at.
  const loadOlder = async () => {
    if (!messages[0] || loadingOlder) return;
    setLoadingOlder(true);
    const container = scrollContainerRef.current;
    const previousHeight = container?.scrollHeight ?? 0;
    try {
      const { data } = await client.get(`/messaging/conversations/${activeId}/messages/`, {
        params: { before: messages[0].id },
      });
      setMessages((prev) => [...data.results, ...prev]);
      setHasMore(Boolean(data.has_more));
      requestAnimationFrame(() => {
        if (container) container.scrollTop = container.scrollHeight - previousHeight;
      });
    } catch {
      // leave the button in place to retry
    } finally {
      setLoadingOlder(false);
    }
  };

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
    const isOwnMessage = latest.sender === user?.id;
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
    if (!draft.trim() && !photo) return;
    const body = draft;
    const attached = photo;
    setDraft("");
    setPhoto(null);
    setSendError("");
    try {
      let payload = { body };
      if (attached) {
        payload = new FormData();
        payload.append("body", body);
        payload.append("image", attached);
      }
      const { data } = await client.post(`/messaging/conversations/${activeId}/messages/`, payload);
      appendMessage(data);
    } catch (err) {
      setDraft(body);
      setPhoto(attached);
      setSendError(parseApiError(err, "Message not sent — please try again."));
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
              className={`w-full text-start px-4 py-3 border-b border-line text-sm transition flex gap-3 ${
                c.id === activeId ? "bg-paper" : "hover:bg-paper"
              }`}
            >
              {/* Thumbnail so buyer/seller can tell listings apart at a
                  glance — a title alone isn't enough when someone has
                  several similarly-named animals for sale. */}
              <div className="w-11 h-11 shrink-0 bg-forest-light overflow-hidden">
                {c.listing_image && (
                  <img src={c.listing_image} alt={c.listing_title} className="w-full h-full object-cover" />
                )}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex justify-between items-baseline">
                  <span className="font-medium text-ink truncate">{c.listing_title}</span>
                  {c.unread_count > 0 && (
                    <span className="bg-clay text-paper text-[10px] rounded-full w-4 h-4 flex items-center justify-center shrink-0">
                      {c.unread_count}
                    </span>
                  )}
                </div>
                <p className="text-ink/50 text-xs truncate">
                  {user?.id === c.buyer ? c.seller_name : c.buyer_name}
                  {c.listing_price != null && ` · ${formatCurrency(c.listing_price)}`}
                </p>
                {c.last_message && (
                  <p className="text-ink/40 text-xs truncate mt-0.5">
                    {c.last_message.body || (c.last_message.has_image ? "📷 Photo" : "")}
                  </p>
                )}
              </div>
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
                {activeConversation && (
                  <Link
                    to={`/listings/${activeConversation.listing}`}
                    className="flex items-center gap-3 min-w-0 hover:opacity-80 transition"
                  >
                    <div className="w-9 h-9 shrink-0 bg-forest-light overflow-hidden">
                      {activeConversation.listing_image && (
                        <img
                          src={activeConversation.listing_image}
                          alt={activeConversation.listing_title}
                          className="w-full h-full object-cover"
                        />
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="font-medium text-ink truncate">{activeConversation.listing_title}</p>
                      {activeConversation.listing_price != null && (
                        <p className="text-xs text-ink/50">{formatCurrency(activeConversation.listing_price)}</p>
                      )}
                    </div>
                  </Link>
                )}
              </div>

              <div
                ref={scrollContainerRef}
                onScroll={handleScroll}
                className="flex-1 overflow-y-auto px-4 py-3"
                aria-live="polite"
              >
                {threadStatus === "loading" && <p className="text-sm text-ink/40">Loading…</p>}
                {threadStatus === "error" && <ErrorState onRetry={loadThread} />}
                {threadStatus === "ready" && hasMore && (
                  <div className="text-center my-2">
                    <button
                      type="button"
                      onClick={loadOlder}
                      disabled={loadingOlder}
                      className="text-xs font-mono uppercase tracking-wide text-ink/50 hover:text-ink"
                    >
                      {loadingOlder ? "Loading…" : "Load older messages"}
                    </button>
                  </div>
                )}
                {threadStatus === "ready" &&
                  messages.map((m, i) => {
                    const prev = messages[i - 1];
                    const next = messages[i + 1];
                    const isOwn = m.sender === user?.id;
                    const sameDay = (a, b) => a && new Date(a).toDateString() === new Date(b).toDateString();
                    const withinGroupingWindow = (a, b) => Math.abs(new Date(a) - new Date(b)) < 5 * 60 * 1000;

                    const isNewDay = !sameDay(prev?.created_at, m.created_at);
                    const groupedWithPrev =
                      prev && prev.sender === m.sender && !isNewDay && withinGroupingWindow(prev.created_at, m.created_at);
                    const groupedWithNext =
                      next && next.sender === m.sender && sameDay(m.created_at, next.created_at) && withinGroupingWindow(m.created_at, next.created_at);

                    return (
                      <div key={m.id}>
                        {isNewDay && (
                          <p className="text-center text-[11px] text-ink/40 font-mono uppercase tracking-wide my-3">
                            {formatDateLabel(m.created_at)}
                          </p>
                        )}
                        <div
                          className={`max-w-[75%] px-3 py-2 text-sm ${groupedWithPrev ? "mt-0.5" : "mt-2"} ${
                            isOwn ? "ms-auto bg-ink text-paper" : "bg-paper border border-line text-ink"
                          }`}
                        >
                          {m.has_image && <ChatImage messageId={m.id} />}
                          {m.body && <p className={m.has_image ? "mt-1" : ""}>{m.body}</p>}
                        </div>
                        {!isOwn && m.safety_flag && (
                          <p className="max-w-[75%] mt-1 text-[11px] text-clay border-s-2 border-clay ps-2">
                            {m.safety_flag === "SHARE_CODE"
                              ? "Safety tip: never share a verification code or OTP. Farmora and real buyers will never ask for one."
                              : "Safety tip: don't pay any advance or token money before you've seen the animal in person."}
                          </p>
                        )}
                        {!groupedWithNext && (
                          <p className={`text-[10px] text-ink/40 font-mono mt-0.5 ${isOwn ? "text-end" : "text-start"}`}>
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

              {(photo || sendError) && (
                <div className="border-t border-line px-3 pt-2 text-xs flex items-center gap-2">
                  {photo && (
                    <>
                      <span className="text-ink/60 truncate">📷 {photo.name}</span>
                      <button type="button" onClick={() => setPhoto(null)} className="text-clay">
                        Remove
                      </button>
                    </>
                  )}
                  {sendError && <span className="text-clay">{sendError}</span>}
                </div>
              )}
              <form onSubmit={sendMessage} className="border-t border-line p-3 flex gap-2">
                <input
                  ref={photoInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    setPhoto(e.target.files[0] ?? null);
                    e.target.value = "";
                  }}
                />
                <button
                  type="button"
                  onClick={() => photoInputRef.current?.click()}
                  aria-label="Attach a photo"
                  className="border border-line px-3 text-sm text-ink/70 hover:text-ink hover:border-ink"
                >
                  📷
                </button>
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
