import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import client from "../../api/client";
import { useAuth } from "../../context/AuthContext";

/**
 * Farmora Bot — the Intercom/Fin pattern: a persistent bottom-right
 * launcher, present on every page, that opens into a threaded
 * conversation the user can leave and come back to. Deliberately NOT a
 * modal that resets each time it's closed — history loads from the
 * backend so a returning user sees exactly where they left off, the same
 * behavior every mainstream support-chat widget already trained users to
 * expect.
 *
 * Logged-out visitors still see the launcher (so it's discoverable) but
 * are redirected to log in if they try to actually send a message —
 * consistent with how Contact Seller and Watch This Listing already
 * handle the logged-out case elsewhere in the app.
 */
export default function ChatWidget() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [draft, setDraft] = useState("");
  const [loadedOnce, setLoadedOnce] = useState(false);
  const scrollRef = useRef(null);

  // A different account (or a logout) must never see the previous
  // account's chat: clear everything whenever the signed-in user changes.
  useEffect(() => {
    setMessages([]);
    setLoadedOnce(false);
    setOpen(false);
  }, [user?.id]);

  useEffect(() => {
    if (open && user && !loadedOnce) {
      loadHistory();
    }
    // Deliberately excluding loadedOnce — it's a "have we fetched yet" gate,
    // not a dependency that should retrigger the fetch itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, user]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, open]);

  const loadHistory = async () => {
    setLoading(true);
    try {
      const { data } = await client.get("/chatbot/messages/");
      setMessages(data.results || data);
      setLoadedOnce(true);
    } catch {
      // Silent — the widget still opens with an empty thread and the user
      // can just try sending; a failed history fetch shouldn't block that.
    } finally {
      setLoading(false);
    }
  };

  const handleLauncherClick = () => {
    if (!user) {
      navigate("/login");
      return;
    }
    setOpen((o) => !o);
  };

  const send = async (e) => {
    e.preventDefault();
    const content = draft.trim();
    if (!content || sending) return;

    setDraft("");
    setSending(true);

    // Optimistic append of the user's own message so the UI feels
    // instant even though the assistant reply takes a second or two.
    const tempId = `pending-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: tempId, role: "USER", content, created_at: new Date().toISOString(), pending: true },
    ]);

    try {
      const { data } = await client.post("/chatbot/messages/send/", { content });
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempId),
        data.user_message,
        data.assistant_message,
      ]);
    } catch {
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempId),
        { id: `${tempId}-user`, role: "USER", content, created_at: new Date().toISOString() },
        {
          id: `${tempId}-error`,
          role: "ASSISTANT",
          content: "Couldn't send that — check your connection and try again.",
          created_at: new Date().toISOString(),
          is_stub_response: true,
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={handleLauncherClick}
        aria-label={open ? "Close Farmora Bot" : "Open Farmora Bot"}
        className="fixed bottom-5 end-5 z-50 w-14 h-14 rounded-full bg-ink text-paper shadow-lg flex items-center justify-center hover:bg-forest transition"
      >
        {open ? <CloseIcon /> : <ChatIcon />}
      </button>

      {open && (
        <div className="fixed bottom-24 end-5 z-50 w-[min(360px,calc(100vw-2.5rem))] h-[min(520px,calc(100vh-8rem))] bg-paper-raised border border-line shadow-xl flex flex-col">
          <div className="px-4 py-3 border-b border-line flex items-center gap-2 bg-ink text-paper">
            <span className="w-2 h-2 rounded-full bg-forest-light" aria-hidden="true" />
            <div>
              <p className="font-display text-sm leading-tight">Farmora Bot</p>
              <p className="font-mono text-[10px] uppercase tracking-widest text-paper/60">
                Livestock &amp; platform assistant
              </p>
            </div>
          </div>

          <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
            {loading && <p className="text-xs text-ink/40 font-mono">Loading conversation…</p>}

            {!loading && messages.length === 0 && (
              <div className="text-sm text-ink/60 space-y-2">
                <p>
                  Ask about listing an animal, placing a bid, booking a vet
                  consultation, breed and feeding guidance, or Qurbani-season
                  buying tips.
                </p>
              </div>
            )}

            {messages.map((m) => (
              <ChatBubble key={m.id} message={m} />
            ))}

            {sending && (
              <div className="flex justify-start">
                <div className="bg-paper border border-line px-3 py-2 text-xs text-ink/50 font-mono">
                  Farmora Bot is typing…
                </div>
              </div>
            )}
          </div>

          <form onSubmit={send} className="border-t border-line p-2 flex gap-2">
            <input
              type="text"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Ask Farmora Bot…"
              className="flex-1 border border-line bg-paper px-3 py-2 text-sm focus:outline-none focus:border-ink"
            />
            <button
              type="submit"
              disabled={!draft.trim() || sending}
              className="px-3 py-2 bg-ink text-paper text-sm disabled:opacity-40"
            >
              Send
            </button>
          </form>
        </div>
      )}
    </>
  );
}

function ChatBubble({ message }) {
  const isUser = message.role === "USER";
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[85%] px-3 py-2 text-sm ${
          isUser
            ? "bg-ink text-paper"
            : "bg-paper border border-line text-ink"
        }`}
      >
        <p className="whitespace-pre-wrap">{message.content}</p>
        {message.is_stub_response && (
          <p className="mt-1 font-mono text-[10px] uppercase tracking-widest text-gold-dark">
            placeholder reply
          </p>
        )}
      </div>
    </div>
  );
}

function ChatIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M4 4h16v11H8l-4 4V4z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M5 5l14 14M19 5L5 19" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}
