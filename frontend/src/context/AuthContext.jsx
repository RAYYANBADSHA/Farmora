import { createContext, useContext, useState, useEffect } from "react";
import client from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadProfile = async () => {
    try {
      const { data } = await client.get("/auth/profile/");
      setUser(data);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (localStorage.getItem("access_token")) {
      loadProfile();
    } else {
      setLoading(false);
    }
  }, []);

  const storeTokens = async (data) => {
    localStorage.setItem("access_token", data.access);
    localStorage.setItem("refresh_token", data.refresh);
    await loadProfile();
  };

  // Both login paths return either tokens, or — for admin accounts — a
  // second-factor challenge ({two_factor_required, challenge,
  // otp_destination}) which the caller completes with verifyTwoFactor.
  const login = async (username, password) => {
    const { data } = await client.post("/auth/login/", { username, password });
    if (data.two_factor_required) return data;
    await storeTokens(data);
    return null;
  };

  const loginWithGoogleCredential = async (credential) => {
    const { data } = await client.post("/auth/social/google/", { credential });
    if (data.two_factor_required) return data;
    await storeTokens(data);
    return null;
  };

  const verifyTwoFactor = async (challenge, code) => {
    const { data } = await client.post("/auth/login/verify/", { challenge, code });
    await storeTokens(data);
  };

  // Used after a password change, which ends every other session and
  // returns a fresh pair for this one.
  const replaceTokens = (data) => {
    localStorage.setItem("access_token", data.access);
    localStorage.setItem("refresh_token", data.refresh);
  };

  const register = async (payload) => {
    // No auto-login anymore — the account needs its OTP code confirmed
    // first (see VerifyRegistrationOTPView on the backend). Returns
    // {username, otp_channel, otp_destination} so the caller can show the
    // code-entry screen.
    const { data } = await client.post("/auth/register/", payload);
    return data;
  };

  const verifyRegistrationOtp = async (username, code) => {
    const { data } = await client.post("/auth/register/verify/", { username, code });
    localStorage.setItem("access_token", data.access);
    localStorage.setItem("refresh_token", data.refresh);
    await loadProfile();
  };

  const resendRegistrationOtp = async (username) => {
    const { data } = await client.post("/auth/register/resend/", { username });
    return data;
  };

  const clearSession = () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    setUser(null);
  };

  const logout = () => {
    // End the session on the server too (blacklists the refresh token).
    // Fire-and-forget: the local logout must happen even if this fails.
    const refresh = localStorage.getItem("refresh_token");
    if (refresh) client.post("/auth/logout/", { refresh }).catch(() => {});
    clearSession();
  };

  return (
    <AuthContext.Provider
      value={{
        user, loading, login, loginWithGoogleCredential, verifyTwoFactor, register,
        verifyRegistrationOtp, resendRegistrationOtp, logout, clearSession, replaceTokens,
        reloadProfile: loadProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
