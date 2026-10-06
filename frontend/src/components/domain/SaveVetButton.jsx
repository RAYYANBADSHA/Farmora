import { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import client from "../../api/client";

/**
 * Star bookmark toggle — "save this vet for later" without booking yet.
 * Optimistic: flips immediately, rolls back only if the request fails.
 */
export default function SaveVetButton({ vetId, isSaved, onChange, className = "" }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [pending, setPending] = useState(false);

  const toggle = async (e) => {
    e.preventDefault();
    e.stopPropagation();

    if (!user) {
      navigate(`/login?next=${encodeURIComponent(location.pathname)}`);
      return;
    }

    setPending(true);
    onChange(!isSaved);
    try {
      if (isSaved) {
        await client.delete(`/vet/saved/${vetId}/`);
      } else {
        await client.post("/vet/saved/", { vet: vetId });
      }
    } catch {
      onChange(isSaved);
    } finally {
      setPending(false);
    }
  };

  return (
    <button
      onClick={toggle}
      disabled={pending}
      aria-label={isSaved ? "Remove from saved vets" : "Save vet for later"}
      title={isSaved ? "Saved — click to remove" : "Save for later"}
      className={`text-lg leading-none transition-colors ${isSaved ? "text-gold-dark" : "text-ink/30 hover:text-ink/60"} ${className}`}
    >
      {isSaved ? "★" : "☆"}
    </button>
  );
}
