import { useEffect, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import client from "../api/client";
import Header from "../components/layout/Header";
import ListingForm from "../components/domain/ListingForm";
import ErrorState from "../components/ui/ErrorState";
import Alert from "../components/ui/Alert";
import { usePageTitle } from "../hooks/usePageTitle";

export default function EditListing() {
  usePageTitle("Edit listing");
  const { id } = useParams();
  const navigate = useNavigate();
  const [listing, setListing] = useState(null);
  const [status, setStatus] = useState("loading"); // loading | ready | error | locked

  const load = () => {
    setStatus("loading");
    client
      .get(`/listings/${id}/`)
      .then(({ data }) => {
        setListing(data);
        setStatus(data.can_be_modified ? "ready" : "locked");
      })
      .catch(() => setStatus("error"));
  };

  useEffect(load, [id]);

  const handleSubmit = async (formValues) => {
    const { auction_deadline, listing_mode, ...editableFields } = formValues;
    const payload = { ...editableFields };
    if (listing.listing_mode === "AUCTION") payload.auction_deadline = auction_deadline;
    await client.patch(`/listings/${id}/`, payload);
    navigate(`/listings/${id}`);
  };

  if (status === "loading") {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <p className="p-6 text-ink/50 font-mono text-sm">Loading…</p>
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <div className="max-w-xl mx-auto px-6 py-10">
          <ErrorState onRetry={load} />
        </div>
      </div>
    );
  }

  if (status === "locked") {
    return (
      <div className="min-h-screen bg-paper">
        <Header />
        <div className="max-w-xl mx-auto px-6 py-10">
          <Alert variant="warning">
            This listing can no longer be edited — it either already has bids or is no longer active.
          </Alert>
          <Link to={`/listings/${id}`} className="text-forest text-sm mt-4 inline-block">
            &larr; Back to listing
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="px-4 py-10">
        <div className="max-w-xl mx-auto mb-4">
          <h1 className="font-display text-2xl text-ink">Edit Listing</h1>
          <p className="text-sm text-ink/50">
            Photos and video can't be changed after publishing yet — this is coming in a future update.
            Editing a live listing sends it back for admin review before it's visible again.
          </p>
        </div>
        <div className="max-w-xl mx-auto">
          <ListingForm mode="edit" initialValues={listing} onSubmit={handleSubmit} submitLabel="Save Changes" />
        </div>
      </div>
    </div>
  );
}
