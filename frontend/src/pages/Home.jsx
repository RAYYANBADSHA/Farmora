import { useEffect, useState } from "react";
import client from "../api/client";
import { useAuth } from "../context/AuthContext";

export default function Home() {
  const { user, logout } = useAuth();
  const [listings, setListings] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    client.get("/listings/")
      .then(({ data }) => setListings(data.results ?? data))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="min-h-screen bg-farmora-cream">
      <header className="flex justify-between items-center px-6 py-4 bg-white shadow-sm">
        <h1 className="text-xl font-bold text-farmora-green">Farmora</h1>
        {user ? (
          <div className="flex items-center gap-3 text-sm">
            <span>Hi, {user.username} ({user.role})</span>
            <button onClick={logout} className="text-red-600">Log out</button>
          </div>
        ) : (
          <a href="/login" className="text-farmora-green font-medium">Log in</a>
        )}
      </header>

      <main className="max-w-6xl mx-auto px-6 py-8">
        <h2 className="text-lg font-semibold mb-4">Active Listings</h2>
        {loading ? (
          <p className="text-gray-500">Loading listings...</p>
        ) : listings.length === 0 ? (
          <p className="text-gray-500">No active listings yet. Be the first to list an animal.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {listings.map((l) => (
              <div key={l.id} className="bg-white rounded-xl shadow-sm overflow-hidden">
                {l.primary_image && (
                  <img src={l.primary_image} alt={l.title} className="w-full h-40 object-cover" />
                )}
                <div className="p-4">
                  <h3 className="font-semibold">{l.title}</h3>
                  <p className="text-sm text-gray-500">{l.breed} · {l.location}</p>
                  <p className="text-farmora-green font-bold mt-2">Rs. {l.starting_price}</p>
                  {l.health_status && l.health_status !== "PENDING" && (
                    <span className={`inline-block mt-2 text-xs px-2 py-1 rounded-full ${
                      l.health_status === "HEALTHY" ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"
                    }`}>
                      {l.health_status}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
