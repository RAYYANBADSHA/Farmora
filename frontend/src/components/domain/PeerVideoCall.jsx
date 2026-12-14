import { useCallback, useEffect, useRef, useState } from "react";
import client, { WS_BASE } from "../../api/client";

/*
 * Farmora's own video call (VIDEO_PROVIDER=p2p): browser-to-browser WebRTC.
 *
 * Audio/video go directly between the two browsers. The backend WebSocket
 * (backend/vet/consumers.py) only passes the set-up messages, and only
 * between this appointment's patient and vet while it's confirmed, paid and
 * open. No third-party video service, account or card is involved.
 *
 * Who connects to whom: the vet always sends the offer and the patient
 * always answers, so the two browsers never both start at once. Whoever is
 * in the room first hears "peer-joined" when the other arrives and replies
 * "hello", so the vet learns the patient is there whichever order they
 * join in. Both audio and video transceivers are created up front, so
 * muting, turning the camera off and screen sharing just swap or pause
 * tracks — the call is never renegotiated mid-way.
 */

const MEDIA_ERRORS = {
  NotAllowedError:
    "Your browser is blocking the camera or microphone. Click the camera icon in the address bar, choose Allow, then reload this page.",
  NotFoundError: "No camera or microphone was found. You can still join and see and hear the other person.",
  NotReadableError:
    "Your camera or microphone is being used by another app or browser (Zoom, Teams, another window). Close it and reload, or join without it.",
  OverconstrainedError: "Your camera doesn't support the requested settings. You can still join with audio only.",
};
const INSECURE_CONTEXT =
  "This browser won't allow camera access on this address. Open Farmora on http://localhost or over HTTPS.";

function describeMediaError(err) {
  return MEDIA_ERRORS[err?.name] || "Your camera or microphone couldn't be started. You can still join without them.";
}

async function getLocalMedia() {
  if (!navigator.mediaDevices?.getUserMedia) return { stream: new MediaStream(), warning: INSECURE_CONTEXT };
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true },
      video: { width: { ideal: 1280 }, height: { ideal: 720 } },
    });
    return { stream, warning: "" };
  } catch (videoErr) {
    // Camera missing or busy (common when testing two browsers on one PC):
    // fall back to microphone only, then to receive-only.
    if (videoErr?.name === "NotAllowedError") return { stream: new MediaStream(), warning: describeMediaError(videoErr) };
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      return { stream, warning: `${describeMediaError(videoErr)} Joining with your microphone only.` };
    } catch (audioErr) {
      return { stream: new MediaStream(), warning: describeMediaError(audioErr) };
    }
  }
}

// --- icons -------------------------------------------------------------
const Icon = ({ d, off }) => (
  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {d}
    {off && <line x1="3" y1="3" x2="21" y2="21" />}
  </svg>
);
const MicIcon = ({ off }) => (
  <Icon off={off} d={<><rect x="9" y="2" width="6" height="12" rx="3" /><path d="M5 10a7 7 0 0 0 14 0M12 17v5" /></>} />
);
const CamIcon = ({ off }) => (
  <Icon off={off} d={<><rect x="2" y="6" width="14" height="12" rx="2" /><path d="m16 10 6-4v12l-6-4" /></>} />
);
const ShareIcon = () => <Icon d={<><rect x="2" y="4" width="20" height="13" rx="2" /><path d="M8 21h8M12 17v4M9 10l3-3 3 3M12 7v7" /></>} />;
const LeaveIcon = () => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M12 9c-1.6 0-3.15.25-4.6.72v3.1c0 .39-.23.74-.56.9-.98.49-1.87 1.12-2.66 1.85-.18.18-.43.28-.7.28-.28 0-.53-.11-.71-.29L.29 13.08a.956.956 0 0 1 0-1.36C3.34 8.78 7.46 7 12 7s8.66 1.78 11.71 4.72c.18.18.29.44.29.7 0 .28-.11.53-.29.71l-2.48 2.48c-.18.18-.43.29-.71.29-.27 0-.52-.11-.7-.28a11.27 11.27 0 0 0-2.67-1.85.996.996 0 0 1-.56-.9v-3.1C15.15 9.25 13.6 9 12 9Z" />
  </svg>
);

function ControlButton({ label, active = true, danger = false, disabled = false, onClick, children }) {
  const tone = danger
    ? "bg-[#D93025] hover:bg-[#B3261E] text-white px-6"
    : active
      ? "bg-[#33433F] hover:bg-[#3E504B] text-[#EDE7D9]"
      : "bg-[#E2705C] hover:bg-[#C95F4C] text-white";
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      className={`h-12 min-w-12 rounded-full flex items-center justify-center transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${tone}`}
    >
      {children}
    </button>
  );
}

function Avatar({ name, large = false }) {
  const initial = (name || "?").replace(/^Dr\.\s*/, "").trim().charAt(0).toUpperCase() || "?";
  return (
    <div className="flex flex-col items-center gap-3">
      <div
        className={`rounded-full bg-[#C98A2B] text-white flex items-center justify-center font-display ${large ? "h-28 w-28 text-5xl" : "h-12 w-12 text-xl"}`}
      >
        {initial}
      </div>
      {large && <p className="text-[#EDE7D9] text-sm">{name}</p>}
    </div>
  );
}

// --- component ---------------------------------------------------------
export default function PeerVideoCall({ appointmentId, room, otherParty, onJoined, onPeerChange, onLeft, onFatal }) {
  const isVet = room.role === "vet";

  const [stage, setStage] = useState("preparing"); // preparing | prejoin | joining | call
  const [warning, setWarning] = useState("");
  const [micOn, setMicOn] = useState(true);
  const [camOn, setCamOn] = useState(true);
  const [sharing, setSharing] = useState(false);
  const [hasCam, setHasCam] = useState(false);
  const [hasMic, setHasMic] = useState(false);
  const [peerHere, setPeerHere] = useState(false);
  const [connState, setConnState] = useState("new");
  const [remote, setRemote] = useState({ mic: true, cam: true, sharing: false });
  const [hasRemoteVideo, setHasRemoteVideo] = useState(false);

  const localStreamRef = useRef(null);
  const screenTrackRef = useRef(null);
  const pcRef = useRef(null);
  const videoSenderRef = useRef(null);
  const pendingIceRef = useRef([]);
  const wsRef = useRef(null);
  const leavingRef = useRef(false);
  const reconnectsRef = useRef(0);
  const localVideoRef = useRef(null);
  const remoteVideoRef = useRef(null);
  const stateRef = useRef({ micOn: true, camOn: true, sharing: false });
  const startCallRef = useRef(null);

  const send = useCallback((message) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(message));
  }, []);

  const sendState = useCallback(() => {
    const s = stateRef.current;
    send({ type: "state", mic: s.micOn, cam: s.camOn, sharing: s.sharing });
  }, [send]);

  const showLocal = useCallback(() => {
    const el = localVideoRef.current;
    if (!el) return;
    const screen = screenTrackRef.current;
    el.srcObject = screen ? new MediaStream([screen]) : localStreamRef.current;
  }, []);

  const closePeer = useCallback(() => {
    const pc = pcRef.current;
    pcRef.current = null;
    videoSenderRef.current = null;
    pendingIceRef.current = [];
    if (pc) {
      pc.ontrack = null;
      pc.onicecandidate = null;
      pc.onconnectionstatechange = null;
      pc.close();
    }
    if (remoteVideoRef.current) remoteVideoRef.current.srcObject = null;
    setHasRemoteVideo(false);
    setConnState("new");
  }, []);

  // Reads refs only, so it never goes stale.
  const outgoingVideoTrack = useCallback(
    () => screenTrackRef.current || localStreamRef.current?.getVideoTracks()[0] || null,
    [],
  );

  const newPeer = useCallback(() => {
    closePeer();
    const pc = new RTCPeerConnection({ iceServers: room.ice_servers || [] });
    const remoteStream = new MediaStream();
    pc.onicecandidate = (e) => {
      if (e.candidate) send({ type: "ice", candidate: e.candidate.toJSON() });
    };
    pc.ontrack = (e) => {
      remoteStream.addTrack(e.track);
      if (remoteVideoRef.current) remoteVideoRef.current.srcObject = remoteStream;
      if (e.track.kind === "video") {
        e.track.onunmute = () => setHasRemoteVideo(true);
        e.track.onmute = () => setHasRemoteVideo(false);
        if (!e.track.muted) setHasRemoteVideo(true);
      }
    };
    pc.onconnectionstatechange = () => {
      setConnState(pc.connectionState);
      // A dropped network path: the vet starts over with a fresh offer.
      if (pc.connectionState === "failed" && isVet && pcRef.current === pc) {
        setTimeout(() => {
          if (pcRef.current === pc) startCallRef.current?.();
        }, 1000);
      }
    };
    pcRef.current = pc;
    return pc;
  }, [closePeer, isVet, room.ice_servers, send]);

  const flushIce = useCallback(async (pc) => {
    const queued = pendingIceRef.current;
    pendingIceRef.current = [];
    for (const candidate of queued) {
      try {
        await pc.addIceCandidate(candidate);
      } catch {
        /* stale candidate from an earlier attempt */
      }
    }
  }, []);

  // Vet side: open the connection.
  const startCall = useCallback(async () => {
    const pc = newPeer();
    const audio = localStreamRef.current?.getAudioTracks()[0];
    pc.addTransceiver(audio || "audio", { direction: "sendrecv" });
    const videoTransceiver = pc.addTransceiver(outgoingVideoTrack() || "video", { direction: "sendrecv" });
    videoSenderRef.current = videoTransceiver.sender;
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    send({ type: "offer", sdp: pc.localDescription.sdp });
    sendState();
  }, [newPeer, outgoingVideoTrack, send, sendState]);

  useEffect(() => {
    startCallRef.current = startCall;
  }, [startCall]);

  // Patient side: answer the vet's offer.
  const answerCall = useCallback(
    async (sdp) => {
      const pc = newPeer();
      await pc.setRemoteDescription({ type: "offer", sdp });
      const audio = localStreamRef.current?.getAudioTracks()[0] || null;
      for (const t of pc.getTransceivers()) {
        t.direction = "sendrecv";
        if (t.receiver.track.kind === "audio") {
          await t.sender.replaceTrack(audio);
        } else {
          await t.sender.replaceTrack(outgoingVideoTrack());
          videoSenderRef.current = t.sender;
        }
      }
      const answer = await pc.createAnswer();
      await pc.setLocalDescription(answer);
      send({ type: "answer", sdp: pc.localDescription.sdp });
      await flushIce(pc);
      sendState();
    },
    [flushIce, newPeer, outgoingVideoTrack, send, sendState],
  );

  const handleSignal = useCallback(
    async (msg) => {
      switch (msg.type) {
        case "welcome":
          reconnectsRef.current = 0;
          setStage("call");
          onJoined?.();
          break;
        case "peer-joined":
          setPeerHere(true);
          send({ type: "hello" });
          sendState();
          if (isVet) await startCall();
          break;
        case "hello":
          setPeerHere(true);
          if (isVet) await startCall();
          break;
        case "offer":
          if (!isVet) await answerCall(msg.sdp);
          break;
        case "answer":
          if (isVet && pcRef.current && pcRef.current.signalingState === "have-local-offer") {
            await pcRef.current.setRemoteDescription({ type: "answer", sdp: msg.sdp });
            await flushIce(pcRef.current);
          }
          break;
        case "ice": {
          const pc = pcRef.current;
          if (pc && pc.remoteDescription) {
            try {
              await pc.addIceCandidate(msg.candidate);
            } catch {
              /* ignore */
            }
          } else {
            pendingIceRef.current.push(msg.candidate);
          }
          break;
        }
        case "state":
          setRemote({ mic: msg.mic !== false, cam: msg.cam !== false, sharing: !!msg.sharing });
          break;
        case "bye":
        case "peer-left":
          setPeerHere(false);
          setRemote({ mic: true, cam: true, sharing: false });
          closePeer();
          break;
        case "replaced":
          leavingRef.current = true;
          onFatal?.("You opened this consultation in another tab or device, so this one was disconnected.");
          break;
        case "error":
          leavingRef.current = true;
          onFatal?.(msg.detail || "You can't join this consultation.");
          break;
        default:
          break;
      }
    },
    [answerCall, closePeer, flushIce, isVet, onFatal, onJoined, send, sendState, startCall],
  );

  const handleSignalRef = useRef(handleSignal);
  useEffect(() => {
    handleSignalRef.current = handleSignal;
  }, [handleSignal]);

  useEffect(() => onPeerChange?.(peerHere), [peerHere, onPeerChange]);

  const connect = useCallback(async () => {
    // Touch an authenticated endpoint first: it refreshes an expired login
    // token, which the WebSocket (?token=) needs to be current.
    try {
      await client.get(`/vet/appointments/${appointmentId}/room/`);
    } catch (err) {
      onFatal?.(err?.response?.data?.detail || "This consultation room isn't available right now.");
      return;
    }
    if (leavingRef.current) return;
    const token = localStorage.getItem("access_token");
    const ws = new WebSocket(`${WS_BASE}${room.signaling_path}?token=${encodeURIComponent(token || "")}`);
    wsRef.current = ws;
    ws.onmessage = (event) => {
      try {
        handleSignalRef.current(JSON.parse(event.data));
      } catch {
        /* ignore malformed */
      }
    };
    ws.onclose = () => {
      if (wsRef.current !== ws || leavingRef.current) return;
      // Network blip or server restart: reconnect (up to 5 tries).
      setPeerHere(false);
      closePeer();
      if (reconnectsRef.current < 5) {
        reconnectsRef.current += 1;
        setStage("joining");
        setTimeout(() => !leavingRef.current && connect(), 1500 * reconnectsRef.current);
      } else {
        onFatal?.("Lost the connection to Farmora. Check your internet and rejoin.");
      }
    };
  }, [appointmentId, closePeer, onFatal, room.signaling_path]);

  // Camera/mic for the preview, on arrival.
  useEffect(() => {
    let cancelled = false;
    getLocalMedia().then(({ stream, warning: w }) => {
      if (cancelled) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      localStreamRef.current = stream;
      setHasCam(stream.getVideoTracks().length > 0);
      setHasMic(stream.getAudioTracks().length > 0);
      setCamOn(stream.getVideoTracks().length > 0);
      setMicOn(stream.getAudioTracks().length > 0);
      stateRef.current = {
        micOn: stream.getAudioTracks().length > 0,
        camOn: stream.getVideoTracks().length > 0,
        sharing: false,
      };
      setWarning(w);
      setStage("prejoin");
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // Keep the local preview attached whenever the <video> re-mounts.
  useEffect(() => {
    showLocal();
  }, [stage, sharing, showLocal]);

  // Leave cleanly when the page closes or the component unmounts.
  const hangUp = useCallback(() => {
    leavingRef.current = true;
    send({ type: "bye" });
    closePeer();
    const ws = wsRef.current;
    wsRef.current = null;
    if (ws) ws.close();
    screenTrackRef.current?.stop();
    screenTrackRef.current = null;
    localStreamRef.current?.getTracks().forEach((t) => t.stop());
  }, [closePeer, send]);

  useEffect(() => {
    // React's development mode runs this clean-up once on purpose before
    // the real mount; start every mount as "not leaving".
    leavingRef.current = false;
    window.addEventListener("pagehide", hangUp);
    return () => {
      window.removeEventListener("pagehide", hangUp);
      hangUp();
    };
  }, [hangUp]);

  const join = () => {
    leavingRef.current = false;
    reconnectsRef.current = 0;
    setStage("joining");
    connect();
  };

  const leave = () => {
    hangUp();
    onLeft?.();
  };

  const toggleMic = () => {
    const track = localStreamRef.current?.getAudioTracks()[0];
    if (!track) return;
    track.enabled = !track.enabled;
    setMicOn(track.enabled);
    stateRef.current.micOn = track.enabled;
    sendState();
  };

  const toggleCam = () => {
    const track = localStreamRef.current?.getVideoTracks()[0];
    if (!track) return;
    track.enabled = !track.enabled;
    setCamOn(track.enabled);
    stateRef.current.camOn = track.enabled;
    sendState();
  };

  const stopShare = useCallback(async () => {
    const screen = screenTrackRef.current;
    screenTrackRef.current = null;
    if (screen) screen.stop();
    if (videoSenderRef.current) {
      await videoSenderRef.current.replaceTrack(localStreamRef.current?.getVideoTracks()[0] || null);
    }
    setSharing(false);
    stateRef.current.sharing = false;
    sendState();
  }, [sendState]);

  const toggleShare = async () => {
    if (sharing) {
      await stopShare();
      return;
    }
    if (!navigator.mediaDevices?.getDisplayMedia) {
      setWarning("Screen sharing isn't supported in this browser. Use Chrome, Edge or Firefox on a computer.");
      return;
    }
    try {
      const display = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      const track = display.getVideoTracks()[0];
      screenTrackRef.current = track;
      track.onended = () => stopShare();
      if (videoSenderRef.current) await videoSenderRef.current.replaceTrack(track);
      setSharing(true);
      stateRef.current.sharing = true;
      sendState();
    } catch (err) {
      if (err?.name !== "NotAllowedError") setWarning("Screen sharing couldn't start. Please try again.");
    }
  };

  const remoteShowsVideo = peerHere && hasRemoteVideo && (remote.cam || remote.sharing);
  const connecting = peerHere && connState !== "connected";

  const warningBar = warning && (
    <div className="flex items-start justify-between gap-3 px-4 py-2 bg-[#3A2420] text-[#F3E2DF] text-sm">
      <span>{warning}</span>
      <button type="button" className="text-xs underline shrink-0" onClick={() => setWarning("")}>
        Dismiss
      </button>
    </div>
  );

  // --- pre-join screen --------------------------------------------------
  if (stage === "preparing" || stage === "prejoin" || stage === "joining") {
    return (
      <>
        {warningBar}
        <div className="flex-1 min-h-0 flex flex-col lg:flex-row items-center justify-center gap-8 p-6 overflow-auto">
          <div className="w-full max-w-2xl">
            <div className="relative aspect-video bg-black rounded-xl overflow-hidden">
              <video
                ref={localVideoRef}
                autoPlay
                playsInline
                muted
                className={`w-full h-full object-cover -scale-x-100 ${hasCam && camOn ? "" : "invisible"}`}
              />
              {(!hasCam || !camOn) && (
                <div className="absolute inset-0 flex items-center justify-center">
                  {stage === "preparing" ? (
                    <p className="text-[#A9B3AE] text-sm">Starting your camera…</p>
                  ) : (
                    <Avatar name={room.display_name} large />
                  )}
                </div>
              )}
              <div className="absolute bottom-4 inset-x-0 flex justify-center gap-3">
                <ControlButton
                  label={micOn ? "Turn off microphone" : "Turn on microphone"}
                  active={micOn}
                  disabled={!hasMic}
                  onClick={toggleMic}
                >
                  <MicIcon off={!micOn} />
                </ControlButton>
                <ControlButton
                  label={camOn ? "Turn off camera" : "Turn on camera"}
                  active={camOn}
                  disabled={!hasCam}
                  onClick={toggleCam}
                >
                  <CamIcon off={!camOn} />
                </ControlButton>
              </div>
            </div>
          </div>
          <div className="text-center space-y-4 max-w-xs">
            <h2 className="font-display text-2xl text-[#EDE7D9]">Ready to join?</h2>
            <p className="text-sm text-[#A9B3AE]">Your consultation with {otherParty}</p>
            <button
              type="button"
              onClick={join}
              disabled={stage !== "prejoin"}
              className="px-8 py-3 rounded-full bg-[#C98A2B] hover:bg-[#A56F1F] text-white font-medium disabled:opacity-60"
            >
              {stage === "joining" ? "Joining…" : "Join now"}
            </button>
            <p className="text-xs text-[#A9B3AE]">Only you and {otherParty} can enter this room.</p>
          </div>
        </div>
      </>
    );
  }

  // --- in call ------------------------------------------------------------
  return (
    <>
      {warningBar}
      <div className="flex-1 min-h-0 relative p-3 sm:p-4">
        <div className="relative w-full h-full bg-black rounded-xl overflow-hidden">
          <video
            ref={remoteVideoRef}
            autoPlay
            playsInline
            className={`w-full h-full ${remote.sharing ? "object-contain" : "object-cover"} ${remoteShowsVideo ? "" : "invisible"}`}
          />
          {!remoteShowsVideo && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 text-center px-6">
              {peerHere ? (
                <>
                  <Avatar name={otherParty} large />
                  <p className="text-sm text-[#A9B3AE]">
                    {connecting ? "Connecting…" : `${otherParty}'s camera is off`}
                  </p>
                </>
              ) : (
                <>
                  <div className="h-10 w-10 rounded-full border-2 border-[#33433F] border-t-[#C98A2B] animate-spin" />
                  <p className="text-[#EDE7D9]">Waiting for {otherParty} to join…</p>
                  <p className="text-xs text-[#A9B3AE]">They'll appear here as soon as they open the consultation.</p>
                </>
              )}
            </div>
          )}
          {peerHere && (
            <div className="absolute top-3 left-3 flex items-center gap-2 bg-black/50 px-3 py-1 rounded-full text-sm text-white">
              {otherParty}
              {!remote.mic && <MicIcon off />}
              {remote.sharing && <span className="text-xs text-[#E0A83E]">is presenting</span>}
            </div>
          )}

          {/* Self view */}
          <div className="absolute bottom-24 right-3 w-36 sm:w-56 aspect-video bg-[#1B2926] rounded-lg overflow-hidden border border-[#33433F] shadow-lg">
            <video
              ref={localVideoRef}
              autoPlay
              playsInline
              muted
              className={`w-full h-full object-cover ${sharing ? "" : "-scale-x-100"} ${sharing || (hasCam && camOn) ? "" : "invisible"}`}
            />
            {!sharing && (!hasCam || !camOn) && (
              <div className="absolute inset-0 flex items-center justify-center">
                <Avatar name={room.display_name} />
              </div>
            )}
            <span className="absolute bottom-1 left-2 text-[11px] text-white drop-shadow">
              You{sharing ? " (presenting)" : ""}
            </span>
          </div>

          {/* Controls */}
          <div className="absolute bottom-4 inset-x-0 flex justify-center gap-3">
            <ControlButton label={micOn ? "Mute" : "Unmute"} active={micOn} disabled={!hasMic} onClick={toggleMic}>
              <MicIcon off={!micOn} />
            </ControlButton>
            <ControlButton
              label={camOn ? "Turn off camera" : "Turn on camera"}
              active={camOn}
              disabled={!hasCam}
              onClick={toggleCam}
            >
              <CamIcon off={!camOn} />
            </ControlButton>
            <ControlButton label={sharing ? "Stop presenting" : "Share your screen"} active={!sharing} onClick={toggleShare}>
              <ShareIcon />
            </ControlButton>
            <ControlButton label="Leave call" danger onClick={leave}>
              <LeaveIcon />
            </ControlButton>
          </div>
        </div>
      </div>
    </>
  );
}
