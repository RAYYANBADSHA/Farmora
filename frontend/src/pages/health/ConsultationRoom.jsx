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

export default function ConsultationRoom() {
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

  const otherParty = user?.id === appointment.patient ? appointment.vet_name : appointment.patient_name;

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer className="max-w-3xl">
        <h1 className="font-display text-2xl text-ink mb-1">Video Consultation</h1>
        <p className="text-sm text-ink/50 mb-6">Room: {room.room_id}</p>

        <Panel>
          {ended ? (
            <div className="text-center py-16">
              <p className="text-ink/70">Call ended.</p>
              <Link to="/health/my-activity" className="text-sm underline text-ink mt-2 inline-block">
                Back to My Health Activity
              </Link>
            </div>
          ) : (
            <>
              <div className="aspect-video bg-ink/90 flex items-center justify-center text-paper/70 text-sm">
                Live video isn't connected yet — this is a placeholder consultation room while the video provider
                is being finalized. Coordinate with {otherParty} via Messages in the meantime.
              </div>
              <div className="flex justify-center gap-3 mt-6">
                <Button variant="destructive" onClick={() => setEnded(true)}>
                  End Call
                </Button>
              </div>
            </>
          )}
        </Panel>
      </PageContainer>
    </div>
  );
}
