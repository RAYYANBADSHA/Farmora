import { Navigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

/**
 * Wrap any route that requires login. Redirects to /login before rendering
 * anything if there's no user — previously, e.g. CreateListing rendered its
 * form and fetched data first, then showed a message after, letting an
 * unauthenticated user see a flash of protected UI.
 *
 * roles: optional array — if provided, also requires user.role to be one of them.
 * requireStaff: optional bool — if true, also requires user.is_staff.
 */
export default function RequireAuth({ children, roles, requireStaff = false }) {
  const { user, loading } = useAuth();

  if (loading) return null; // avoid a flash of redirect while auth state is still loading

  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  if (requireStaff && !user.is_staff) return <Navigate to="/" replace />;

  return children;
}
