import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import Daily from "@daily-co/daily-js";
import client from "../../api/client";
import PeerVideoCall from "../../components/domain/PeerVideoCall";
import { useAuth } from "../../context/AuthContext";
import { parseApiError } from "../../utils/parseApiError";
import { usePageTitle } from "../../hooks/usePageTitle";

/*
 * Video consultation room (Vet-on-Demand).
 *
 * The backend (GET /api/vet/appointments/<id>/room/) is the only thing that
 * talks to Daily with the API key: it checks the caller is this
 * appointment's patient or vet, that it is confirmed and paid, creates the
 * private room if needed and returns a short-lived meeting token for this
 * one user. This page only embeds Daily Prebuilt with that URL + token —
 * no secret ever reaches the browser, and without a token the private room
 * refuses entry.
 *
 * Daily Prebuilt supplies the in-call controls (camera, microphone, screen
 * share, chat, leave) and the pre-join screen where the browser asks for
 * camera/microphone permission. This page adds the Meet-style frame around
 * it: who you're meeting, whether they've joined, a call timer, and clear
 * messages for every way joining can fail.
 */

// Matches the site's dark palette (index.css), so the call looks native.
const DAILY_THEME = {
  colors: {
    accent: "#C98A2B",
    accentText: "#FFFFFF",
    background: "#14201F",
    backgroundAccent: "#1B2926",
    baseText: "#EDE7D9",
    border: "#33433F",
    mainAreaBg: "#0E1716",
    mainAreaBgAccent: "#1B2926",
    mainAreaText: "#EDE7D9",
    supportiveText: "#A9B3AE",
  },
};

const FATAL_MESSAGES = {
  "exp-room": "This consultation's time slot has ended, so the room has closed.",
  "exp-token": "Your access to this room has expired. Reload the page to get a fresh link.",
  "nbf-room": "This room isn't open yet. It opens 30 minutes before the consultation.",
  "nbf-token": "This room isn't open yet. It opens 30 minutes before the consultation.",
  "meeting-full": "This consultation already has both participants in it. If that's you in another tab or device, close it there first.",
  ejected: "You were removed from the call.",
  "no-room": "This video room no longer exists. Reload the page to set up a new one.",
  "not-allowed": "You don't have access to this room.",
  "connection-error": "We lost the connection to the video service. Check your internet and rejoin.",
  // Daily refuses calls on an account with no card saved (VIDEO_PROVIDER=daily).
  "account-missing-payment-method":
    "The Daily.co video account needs a card saved before it can host calls. Ask the site admin to add one, or switch VIDEO_PROVIDER to p2p.",
};

const CAMERA_MESSAGES = {
  permissions:
    "Your browser is blocking the camera or microphone. Click the camera icon in the address bar, choose Allow, then rejoin.",
  "cam-in-use": "Your camera is being used by another app (Zoom, Teams, another tab). Close it and rejoin.",
  "mic-in-use": "Your microphone is being used by another app. Close it and rejoin.",
  "cam-mic-in-use": "Your camera and microphone are being used by another app. Close it and rejoin.",
  "not-found": "No camera or microphone was found. Plug one in, or join with audio/video off.",
  "undefined-mediadevices":
    "This browser can't use the camera here. Open the site over HTTPS (or on localhost) in an up-to-date Chrome, Edge, Firefox or Safari.",
};

function splitJoinUrl(joinUrl) {
  // The backend returns "<room url>?t=<meeting token>".
  const parsed = new URL(joinUrl);
  const token = parsed.searchParams.get("t") || undefined;
  parsed.search = "";
  return { url: parsed.toString(), token };
}

function formatDuration(totalSeconds) {
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

function CenterCard({ title, children }) {
  return (
    <div className="flex-1 flex items-center justify-center p-6">
      <div className="max-w-md w-full text-center space-y-4 bg-[#1B2926] border border-[#33433F] px-6 py-10">
        {title && <h2 className="font-display text-xl text-[#EDE7D9]">{title}</h2>}
        {children}
      </div>
    </div>
  );
}

function RoomButton({ children, variant = "primary", ...props }) {
  const styles =
    variant === "primary"
      ? "bg-[#C98A2B] hover:bg-[#A56F1F] text-white"
      : "border border-[#33433F] hover:bg-[#22332A] text-[#EDE7D9]";
  return (
    <button type="button" className={`px-4 py-2 text-sm font-medium transition-colors ${styles}`} {...props}>
      {children}
    </button>
  );
}

export default function ConsultationRoom() {
  usePageTitle("Video consultation");
  const { id } = useParams();
  const { user } = useAuth();
  const containerRef = useRef(null);

  const [appointment, setAppointment] = useState(null);
  const [room, setRoom] = useState(null);
  // loading | waiting (room not open yet) | lobby | in-call | left | error
  const [phase, setPhase] = useState("loading");
  const [error, setError] = useState("");
  const [mediaWarning, setMediaWarning] = useState("");
  const [otherPresent, setOtherPresent] = useState(false);
  const [joinedAt, setJoinedAt] = useState(null);
  const [elapsed, setElapsed] = useState(0);
  const [attempt, setAttempt] = useState(0);

  const isPatient = appointment ? user?.id === appointment.patient : true;
  const otherParty = appointment ? (isPatient ? `Dr. ${appointment.vet_name}` : appointment.patient_name) : "";
  const backLink = isPatient ? "/health/my-activity" : "/dashboard/vet";

  // 1. Ask the backend for this user's way into the room.
  useEffect(() => {
    let cancelled = false;
    setPhase("loading");
    setError("");
    setMediaWarning("");
    Promise.all([client.get(`/vet/appointments/${id}/room/`), client.get(`/vet/appointments/${id}/`)])
      .then(([roomRes, apptRes]) => {
        if (cancelled) return;
        setRoom(roomRes.data);
        setAppointment(apptRes.data);
        const opensAt = roomRes.data.opens_at ? new Date(roomRes.data.opens_at) : null;
        setPhase(opensAt && opensAt > new Date() ? "waiting" : "lobby");
      })
      .catch((err) => {
        if (cancelled) return;
        setError(parseApiError(err, "This consultation room isn't available right now."));
        setPhase("error");
      });
    return () => {
      cancelled = true;
    };
  }, [id, attempt]);

  // 2. Not open yet: retry by itself the moment it opens.
  useEffect(() => {
    if (phase !== "waiting" || !room?.opens_at) return undefined;
    const delay = Math.min(new Date(room.opens_at) - new Date() + 1000, 2 ** 31 - 1);
    const timer = setTimeout(() => setAttempt((a) => a + 1), Math.max(delay, 1000));
    return () => clearTimeout(timer);
  }, [phase, room]);

  const isDaily = room?.provider === "daily";
  const isP2P = room?.provider === "p2p";

  // Callbacks for Farmora's own call (PeerVideoCall); stable so it doesn't
  // re-run its effects on every render of this page.
  const handleP2PJoined = useCallback(() => {
    setPhase("in-call");
    setJoinedAt((t) => t ?? Date.now());
  }, []);
  const handleP2PLeft = useCallback(() => {
    setPhase("left");
    setJoinedAt(null);
    setOtherPresent(false);
  }, []);
  const handleP2PFatal = useCallback((message) => {
    setError(message);
    setPhase("error");
    setJoinedAt(null);
    setOtherPresent(false);
  }, []);

  // 3. Embed Daily Prebuilt and join with this user's token.
  useEffect(() => {
    // Runs once per room fetch (each Try again / Rejoin fetches a fresh
    // token), not on phase changes — lobby -> in-call must not tear the
    // call down.
    if (!isDaily || !room || (room.opens_at && new Date(room.opens_at) > new Date())) return undefined;
    let cancelled = false;
    let frame = null;

    const refreshPresence = () => {
      if (!frame) return;
      const counts = frame.participantCounts();
      setOtherPresent(counts.present + counts.hidden > 1);
    };

    (async () => {
      // React StrictMode (dev) mounts twice; Daily allows one call object
      // per page, so clear any left over before creating ours.
      const existing = Daily.getCallInstance();
      if (existing) await existing.destroy();
      if (cancelled || !containerRef.current) return;

      if (!navigator.mediaDevices) {
        setMediaWarning(CAMERA_MESSAGES["undefined-mediadevices"]);
      }

      frame = Daily.createFrame(containerRef.current, {
        iframeStyle: { width: "100%", height: "100%", border: "0", background: "#0E1716" },
        showLeaveButton: true,
        showFullscreenButton: true,
        theme: DAILY_THEME,
      });

      frame
        .on("joined-meeting", () => {
          setPhase("in-call");
          setJoinedAt(Date.now());
          refreshPresence();
        })
        .on("participant-joined", refreshPresence)
        .on("participant-left", refreshPresence)
        .on("participant-updated", refreshPresence)
        .on("camera-error", (event) => {
          const type = event?.error?.type;
          setMediaWarning(
            CAMERA_MESSAGES[type] || event?.errorMsg?.errorMsg || "Your camera or microphone couldn't be started.",
          );
        })
        .on("nonfatal-error", (event) => {
          if (event?.type === "screen-share-error") {
            setMediaWarning("Screen sharing was blocked or cancelled. You can try again from the Share button.");
          }
        })
        .on("load-attempt-failed", () => {
          setError("The video call couldn't load. Check your internet connection and try again.");
          setPhase("error");
        })
        .on("error", (event) => {
          setError(
            FATAL_MESSAGES[event?.error?.type] ||
              FATAL_MESSAGES[event?.errorMsg] ||
              event?.errorMsg ||
              "The call ended unexpectedly.",
          );
          setPhase("error");
        })
        .on("left-meeting", () => {
          setPhase((p) => (p === "error" ? p : "left"));
          setJoinedAt(null);
          setOtherPresent(false);
        });

      const { url, token } = splitJoinUrl(room.join_url);
      try {
        await frame.join({ url, token, userName: room.display_name });
      } catch {
        // The "error" / "load-attempt-failed" handlers above already
        // explain what went wrong; nothing more to do here.
      }
    })();

    return () => {
      cancelled = true;
      if (frame) frame.destroy();
    };
  }, [isDaily, room]);

  // 4. Call timer.
  useEffect(() => {
    if (!joinedAt) {
      setElapsed(0);
      return undefined;
    }
    const tick = () => setElapsed(Math.floor((Date.now() - joinedAt) / 1000));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [joinedAt]);

  const rejoin = useCallback(() => setAttempt((a) => a + 1), []);

  const statusPill = (() => {
    if (phase === "in-call") {
      return otherPresent ? (
        <span className="inline-flex items-center gap-2 text-[#83AB84]">
          <span className="h-2 w-2 rounded-full bg-[#83AB84]" /> Connected · {formatDuration(elapsed)}
        </span>
      ) : (
        <span className="inline-flex items-center gap-2 text-[#E0A83E]">
          <span className="h-2 w-2 rounded-full bg-[#E0A83E] animate-pulse" /> Waiting for {otherParty} ·{" "}
          {formatDuration(elapsed)}
        </span>
      );
    }
    if (phase === "lobby") return <span className="text-[#A9B3AE]">Check your camera and microphone, then join</span>;
    return null;
  })();

  return (
    <div className="h-[100dvh] flex flex-col bg-[#0E1716] text-[#EDE7D9]">
      {/* Top bar */}
      <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3 border-b border-[#33433F] bg-[#14201F]">
        <div className="flex items-center gap-3 min-w-0">
          <Link to={backLink} className="text-sm text-[#A9B3AE] hover:text-[#EDE7D9] shrink-0" aria-label="Back">
            ← Back
          </Link>
          <div className="min-w-0">
            <h1 className="font-display text-base sm:text-lg truncate">
              Video consultation{otherParty ? ` with ${otherParty}` : ""}
            </h1>
            {appointment && (
              <p className="text-xs text-[#A9B3AE] truncate">
                {appointment.slot_detail?.date} at {appointment.slot_detail?.start_time?.slice(0, 5)} ·{" "}
                {appointment.reason}
              </p>
            )}
          </div>
        </div>
        <div className="flex items-center gap-4 text-xs sm:text-sm">
          {statusPill}
          <span className="hidden md:inline-flex items-center gap-1 text-[#A9B3AE]" title="Private room">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <rect x="4" y="11" width="16" height="10" rx="2" />
              <path d="M8 11V7a4 4 0 0 1 8 0v4" />
            </svg>
            Private: only you and {otherParty || "your vet"}
          </span>
        </div>
      </header>

      {mediaWarning && (phase === "lobby" || phase === "in-call") && (
        <div className="flex items-start justify-between gap-3 px-4 py-2 bg-[#3A2420] text-[#F3E2DF] text-sm">
          <span>{mediaWarning}</span>
          <button type="button" className="text-xs underline shrink-0" onClick={() => setMediaWarning("")}>
            Dismiss
          </button>
        </div>
      )}

      {/* Main area */}
      {phase === "loading" && (
        <CenterCard>
          <div className="mx-auto h-8 w-8 rounded-full border-2 border-[#33433F] border-t-[#C98A2B] animate-spin" />
          <p className="text-[#A9B3AE]">Preparing your private consultation room…</p>
        </CenterCard>
      )}

      {phase === "error" && (
        <CenterCard title="Can't join the consultation">
          <p className="text-[#A9B3AE]">{error}</p>
          <div className="flex justify-center gap-3">
            <RoomButton onClick={rejoin}>Try again</RoomButton>
            <Link to={backLink}>
              <RoomButton variant="secondary">Back to appointments</RoomButton>
            </Link>
          </div>
        </CenterCard>
      )}

      {phase === "waiting" && room && (
        <CenterCard title="The room isn't open yet">
          <p className="text-[#A9B3AE]">
            It opens 30 minutes before your consultation, at{" "}
            <span className="text-[#EDE7D9]">{new Date(room.opens_at).toLocaleString()}</span>.
          </p>
          <p className="text-xs text-[#A9B3AE]">Keep this page open and it will let you in automatically.</p>
        </CenterCard>
      )}

      {phase === "left" && (
        <CenterCard title="You left the consultation">
          <p className="text-[#A9B3AE]">You can rejoin while the consultation slot is still open.</p>
          <div className="flex justify-center gap-3">
            <RoomButton onClick={rejoin}>Rejoin</RoomButton>
            <Link to={backLink}>
              <RoomButton variant="secondary">Back to appointments</RoomButton>
            </Link>
          </div>
        </CenterCard>
      )}

      {/* Daily Prebuilt mounts here. Always in the DOM for Daily, so the
          frame is never orphaned; hidden outside the lobby and the call. */}
      {isDaily && (
        <div
          ref={containerRef}
          className={phase === "lobby" || phase === "in-call" ? "flex-1 min-h-0" : "hidden"}
        />
      )}

      {/* Farmora's own browser-to-browser call (VIDEO_PROVIDER=p2p). */}
      {isP2P && (phase === "lobby" || phase === "in-call") && (
        <PeerVideoCall
          key={attempt}
          appointmentId={id}
          room={room}
          otherParty={otherParty}
          onJoined={handleP2PJoined}
          onPeerChange={setOtherPresent}
          onLeft={handleP2PLeft}
          onFatal={handleP2PFatal}
        />
      )}

      {/* Other providers (VIDEO_PROVIDER=jitsi / stub), kept working. */}
      {!isDaily && !isP2P && phase === "lobby" && room?.provider === "jitsi" && (
        <CenterCard title="Your private video room is ready">
          <p className="text-[#A9B3AE] text-sm">
            The call opens in a new tab on Jitsi Meet (free). Keep this page open to come back.
          </p>
          <a
            href={`${room.join_url}#userInfo.displayName=${encodeURIComponent(JSON.stringify(room.display_name || ""))}&config.prejoinPageEnabled=true`}
            target="_blank"
            rel="noreferrer"
            className="inline-block"
          >
            <RoomButton>Join video call</RoomButton>
          </a>
          <ul className="text-xs text-[#A9B3AE] text-start list-disc ps-5 space-y-1">
            <li>When the browser asks, allow the camera and microphone.</li>
            <li>
              {isPatient
                ? `If Jitsi says it's waiting for the host, ${otherParty} hasn't started the call yet. Leave the tab open and you'll be let in.`
                : "You're the host: Jitsi asks the first person in the room to sign in once (Google, GitHub or Facebook). After that the patient joins straight in."}
            </li>
            <li>Camera, microphone, screen sharing and leave buttons are along the bottom of the call.</li>
            <li>Only you and {otherParty} have this room's link. Don't share it.</li>
          </ul>
        </CenterCard>
      )}
      {!isDaily && !isP2P && phase === "lobby" && room?.provider !== "jitsi" && (
        <CenterCard title="Video calling is turned off">
          <p className="text-[#A9B3AE]">Coordinate with {otherParty} via Messages.</p>
        </CenterCard>
      )}
    </div>
  );
}
