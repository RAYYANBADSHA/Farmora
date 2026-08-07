import { BrowserRouter, Routes, Route } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import RequireAuth from "./components/layout/RequireAuth";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Register from "./pages/Register";
import ListingDetail from "./pages/ListingDetail";
import CreateListing from "./pages/CreateListing";
import EditListing from "./pages/EditListing";
import Messages from "./pages/Messages";
import AccountDashboard from "./pages/dashboard/AccountDashboard";
import AdminDashboard from "./pages/dashboard/AdminDashboard";
import VerificationRequests from "./pages/dashboard/VerificationRequests";
import AdminUsers from "./pages/dashboard/AdminUsers";
import Profile from "./pages/Profile";
import NotFound from "./pages/NotFound";
import HealthCenter from "./pages/health/HealthCenter";
import DietAdvisor from "./pages/health/DietAdvisor";
import VetDirectory from "./pages/health/VetDirectory";
import VetProfile from "./pages/health/VetProfile";
import MyHealthActivity from "./pages/health/MyHealthActivity";
import ConsultationRoom from "./pages/health/ConsultationRoom";
import VetDashboard from "./pages/dashboard/VetDashboard";
import VetAvailability from "./pages/dashboard/VetAvailability";

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/listings/:id" element={<ListingDetail />} />

          {/* Health Center — browsable by anyone; login is only required to
              book a vet or have results saved (enforced by the API, and by
              inline prompts in these pages rather than a route-level
              RequireAuth, since half of each page is meant to work logged out). */}
          <Route path="/health" element={<HealthCenter />} />
          <Route path="/health/diet-advisor" element={<DietAdvisor />} />
          <Route path="/health/vets" element={<VetDirectory />} />
          <Route path="/health/vets/:id" element={<VetProfile />} />
          <Route
            path="/health/my-activity"
            element={
              <RequireAuth>
                <MyHealthActivity />
              </RequireAuth>
            }
          />
          <Route
            path="/consultation/:id/room"
            element={
              <RequireAuth>
                <ConsultationRoom />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard/vet"
            element={
              <RequireAuth roles={["VET"]}>
                <VetDashboard />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard/vet/availability"
            element={
              <RequireAuth roles={["VET"]}>
                <VetAvailability />
              </RequireAuth>
            }
          />

          <Route
            path="/listings/new"
            element={
              <RequireAuth roles={["TRADER"]}>
                <CreateListing />
              </RequireAuth>
            }
          />
          <Route
            path="/listings/:id/edit"
            element={
              <RequireAuth roles={["TRADER"]}>
                <EditListing />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard"
            element={
              <RequireAuth roles={["TRADER"]}>
                <AccountDashboard />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard/admin"
            element={
              <RequireAuth requireStaff>
                <AdminDashboard />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard/admin/verification"
            element={
              <RequireAuth requireStaff>
                <VerificationRequests />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard/admin/users"
            element={
              <RequireAuth requireStaff>
                <AdminUsers />
              </RequireAuth>
            }
          />
          <Route
            path="/profile"
            element={
              <RequireAuth>
                <Profile />
              </RequireAuth>
            }
          />

          <Route
            path="/messages"
            element={
              <RequireAuth>
                <Messages />
              </RequireAuth>
            }
          />

          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
