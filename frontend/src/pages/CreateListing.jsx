import { useNavigate } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../context/AuthContext";
import Header from "../components/layout/Header";
import ListingForm from "../components/domain/ListingForm";

export default function CreateListing() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (formData) => {
    const { data: listing } = await client.post("/listings/", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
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
