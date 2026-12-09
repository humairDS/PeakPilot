import axios from "axios";

// Locally this falls back to the Flask dev server.
// In production set VITE_API_URL (e.g. in Vercel project settings) to the
// deployed backend URL, e.g. https://peakpilot-api.onrender.com
const api = axios.create({
  baseURL: (import.meta.env.VITE_API_URL || "http://127.0.0.1:5000").replace(/\/$/, ""),
  // Free hosting sleeps when idle and AI plans take a while: be patient.
  timeout: 120000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");

  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }

  return config;
});

let redirecting = false;

// flask-jwt-extended answers 401 for missing/expired tokens and 422 for
// malformed ones (e.g. after the server's secret key changed).
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status;
    const isJwtError = Boolean(error.response?.data?.msg);
    const isAuthRequest = error.config?.url?.startsWith("/auth/");

    if (!isAuthRequest && (status === 401 || (status === 422 && isJwtError))) {
      localStorage.removeItem("token");

      if (!redirecting) {
        redirecting = true;
        sessionStorage.setItem("sessionExpiredMessage", "Your session expired. Please log in again.");
        window.location.href = "/login";
      }
    }

    return Promise.reject(error);
  }
);

// Turns any request error into a message a user can understand.
export function errorMessage(error, fallback = "Something went wrong. Please try again.") {
  if (error?.response?.data) {
    const data = error.response.data;
    return data.error || data.message || data.msg || fallback;
  }

  if (error?.code === "ECONNABORTED") {
    return "The server took too long to respond. If it was asleep, try again in a few seconds.";
  }

  if (error?.request) {
    return "Can't reach the PeakPilot server. It may be waking up (free hosting); try again in 30-60 seconds.";
  }

  return fallback;
}

export default api;
