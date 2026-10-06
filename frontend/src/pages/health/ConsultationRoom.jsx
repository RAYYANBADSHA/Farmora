import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import client from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import Header from "../../components/layout/Header";
import PageContainer from "../../components/layout/PageContainer";
import Panel from "../../components/ui/Panel";
import Button from "../../components/ui/Button";
import Alert from "../../components/ui/Alert";
import ErrorState from "../../components/ui/ErrorState";
import { parseApiError } from "../../utils/parseApiError";
import { usePageTitle } from "../../hooks/usePageTitle";

export default function ConsultationRoom() {
  usePageTitle("Video consultation");
  const { id } = useParams();
  const { user } = useAuth();
  const [room, setRoom] = useState(null);
  const [appointment, setAppointment] = useState(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("loading");
  const [ended, setEnded] = useState(false);

  useEffect(() => {
    setStatus("loading");
    Promise.all([client.get(`/vet/appointments/${id}/room/`), client.get(`/vet/appointments/${id}/`)])
      .then(([roomRes, apptRes]) => {
        setRoom(roomRes.data);
        setAppointment(apptRes.data);
        setStatus("ready");
      })
      .catch((err) => {
        setError(parseApiError(err, "This consultation room isn't available right now."));
        setStatus("error");
      });
  }, [id]);

  if (status === "loading") {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <PageContainer>
          <Alert variant="warning" className="mb-4">
            {error}
          </Alert>
          <Link to="/health/my-activity" className="text-sm text-ink underline">
            Back to My Health Activity
          </Link>
        </PageContainer>
      </div>
    );
  }

  const isPatient = user?.id === appointment.patient;
  const otherParty = isPatient ? `Dr. ${appointment.vet_name}` : appointment.patient_name;
  const backLink = isPatient ? "/health/my-activity" : "/dashboard/vet";

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer className="max-w-3xl">
        <h1 className="font-display text-2xl text-ink mb-1">Video Consultation</h1>
        <p className="text-sm text-ink/50 mb-6">With {otherParty}</p>

        <Panel>
          {ended ? (
            <div className="text-center py-16">
              <p className="text-ink/70">Call ended.</p>
              <Link to={backLink} className="text-sm underline text-ink mt-2 inline-block">
                Back to your appointments
              </Link>
            </div>
          ) : room.opens_at && new Date(room.opens_at) > new Date() ? (
            <div className="text-center py-16 space-y-2">
              <p className="text-ink/80">This video room opens 30 minutes before the consultation.</p>
              <p className="text-sm text-ink/50">Come back after {new Date(room.opens_at).toLocaleString()}.</p>
            </div>
          ) : room.embeddable ? (
            <>
              <iframe
                title="Video consultation"
                src={
                  room.provider === "jitsi"
                    ? `${room.join_url}#userInfo.displayName=${encodeURIComponent(JSON.stringify(room.display_name))}&config.prejoinPageEnabled=true`
                    : room.join_url
                }
                allow="camera; microphone; fullscreen; display-capture; autoplay"
                className="w-full aspect-video min-h-[28rem] border-0 bg-ink"
              />
              <div className="flex justify-center gap-3 mt-6">
                <Button variant="destructive" onClick={() => setEnded(true)}>
                  Leave Call
                </Button>
              </div>
            </>
          ) : room.provider === "jitsi" ? (
            <div className="text-center py-10 space-y-4">
              <p className="text-ink/80">Your private video room is ready.</p>
              <a href={room.join_url} target="_blank" rel="noreferrer">
                <Button>Join video call</Button>
              </a>
              <ul className="text-xs text-ink/50 max-w-md mx-auto text-start list-disc ps-5 space-y-1">
                <li>The call opens in a new tab. Allow camera and microphone when your browser asks.</li>
                <li>The first person to join may be asked to sign in with Google — this is a free, one-time step.</li>
                <li>On a phone, the free "Jitsi Meet" app opens the same link.</li>
                <li>Only you and {otherParty} have this room's link. Don't share it.</li>
              </ul>
            </div>
          ) : (
            <div className="aspect-video bg-ink/90 flex items-center justify-center text-paper/70 text-sm px-6 text-center">
              Video calling is turned off on this server. Coordinate with {otherParty} via Messages.
            </div>
          )}
        </Panel>
      </PageContainer>
    </div>
  );
}
