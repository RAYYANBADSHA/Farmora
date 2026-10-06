import { useNavigate } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../context/AuthContext";
import Header from "../components/layout/Header";
import ListingForm from "../components/domain/ListingForm";
import { usePageTitle } from "../hooks/usePageTitle";

export default function CreateListing() {
  usePageTitle("List an animal");
  const { user } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (formData, primaryImage) => {
    const { data: listing } = await client.post("/listings/", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });

    // Formally attach the disease check to the now-created listing, so
    // health_status/health_confidence_score persist on the listing itself
    // (the earlier check on image-select was a preview only — nothing
    // was saved, since there was no listing to attach it to yet).
    if (primaryImage) {
      try {
        const data = new FormData();
        data.append("image", primaryImage);
        data.append("listing", listing.id);
        await client.post("/disease-detection/check/", data, {
          headers: { "Content-Type": "multipart/form-data" },
        });
      } catch {
        // Non-blocking — the listing itself was created successfully;
        // the seller can re-run the check from the listing page later.
      }
    }

    navigate(`/listings/${listing.id}`);
  };

  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="px-4 py-10">
        <div className="max-w-xl mx-auto mb-4">
          <h1 className="font-display text-2xl text-ink">List an Animal</h1>
          <p className="text-sm text-ink/50">Your listing goes live once an admin reviews it.</p>
        </div>
        <div className="max-w-xl mx-auto">
          <ListingForm
            mode="create"
            initialValues={{
              title: "", description: "", animal_type: "COW", breed: "",
              age_months: "", weight_kg: "", purpose: "DAIRY",
              listing_mode: "FIXED", starting_price: "", auction_deadline: "",
              location: user?.location || "",
            }}
            onSubmit={handleSubmit}
            submitLabel="Publish Listing"
          />
        </div>
      </div>
    </div>
  );
}
