import { BrowserRouter, Routes, Route } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import I18nProvider from "./i18n/I18nProvider";
import RequireAuth from "./components/layout/RequireAuth";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Terms from "./pages/Terms";
import Privacy from "./pages/Privacy";
import ListingDetail from "./pages/ListingDetail";
import CreateListing from "./pages/CreateListing";
import EditListing from "./pages/EditListing";
import Messages from "./pages/Messages";
import AccountDashboard from "./pages/dashboard/AccountDashboard";
import AdminDashboard from "./pages/dashboard/AdminDashboard";
import VerificationRequests from "./pages/dashboard/VerificationRequests";
import AdminUsers from "./pages/dashboard/AdminUsers";
import AdminUserDetail from "./pages/dashboard/AdminUserDetail";
import Profile from "./pages/Profile";
import UserProfile from "./pages/UserProfile";
import NotFound from "./pages/NotFound";
import HealthCenter from "./pages/health/HealthCenter";
import DietAdvisor from "./pages/health/DietAdvisor";
import DiseaseCheck from "./pages/health/DiseaseCheck";
import VetDirectory from "./pages/health/VetDirectory";
import VetProfile from "./pages/health/VetProfile";
import MyHealthActivity from "./pages/health/MyHealthActivity";
import ConsultationRoom from "./pages/health/ConsultationRoom";
import VetDashboard from "./pages/dashboard/VetDashboard";
import VetAvailability from "./pages/dashboard/VetAvailability";
import ChatWidget from "./components/domain/ChatWidget";
import Footer from "./components/layout/Footer";
import { About, Contact, Faq, HowItWorks, SafetyTips } from "./pages/InfoPages";
import Billing from "./pages/Billing";
import BillingResult from "./pages/BillingResult";
import ForgotPassword from "./pages/ForgotPassword";
import ResetPassword from "./pages/ResetPassword";
import Unsubscribe from "./pages/Unsubscribe";
import AdminReports from "./pages/dashboard/AdminReports";
import AdminFraudAlerts from "./pages/dashboard/AdminFraudAlerts";
import AdminPayments from "./pages/dashboard/AdminPayments";
import AdminAuditLog from "./pages/dashboard/AdminAuditLog";

export default function App() {
  return (
    <ThemeProvider>
      <I18nProvider>
      <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/notifications/unsubscribe" element={<Unsubscribe />} />
          <Route path="/terms" element={<Terms />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/about" element={<About />} />
          <Route path="/how-it-works" element={<HowItWorks />} />
          <Route path="/faq" element={<Faq />} />
          <Route path="/safety" element={<SafetyTips />} />
          <Route path="/contact" element={<Contact />} />
          <Route path="/listings/:id" element={<ListingDetail />} />
          <Route path="/users/:id" element={<UserProfile />} />

          {/* Health Center — browsable by anyone; login is only required to
              book a vet or have results saved (enforced by the API, and by
              inline prompts in these pages rather than a route-level
              RequireAuth, since half of each page is meant to work logged out). */}
          <Route path="/health" element={<HealthCenter />} />
          <Route
            path="/health/diet-advisor"
            element={
              <RequireAuth>
                <DietAdvisor />
              </RequireAuth>
            }
          />
          <Route
            path="/health/disease-check"
            element={
              <RequireAuth>
                <DiseaseCheck />
              </RequireAuth>
            }
          />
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
            path="/dashboard/admin/reports"
            element={
              <RequireAuth requireStaff>
                <AdminReports />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard/admin/fraud"
            element={
              <RequireAuth requireStaff>
                <AdminFraudAlerts />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard/admin/payments"
            element={
              <RequireAuth requireStaff>
                <AdminPayments />
              </RequireAuth>
            }
          />
          <Route
            path="/dashboard/admin/audit"
            element={
              <RequireAuth requireStaff>
                <AdminAuditLog />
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
            path="/dashboard/admin/users/:id"
            element={
              <RequireAuth requireStaff>
                <AdminUserDetail />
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
          <Route
            path="/billing"
            element={
              <RequireAuth>
                <Billing />
              </RequireAuth>
            }
          />
          <Route
            path="/billing/result"
            element={
              <RequireAuth>
                <BillingResult />
              </RequireAuth>
            }
          />

          <Route path="*" element={<NotFound />} />
        </Routes>
        <Footer />
        <ChatWidget />
      </BrowserRouter>
      </AuthProvider>
      </I18nProvider>
    </ThemeProvider>
  );
}
