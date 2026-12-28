import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { he } from "./i18n/he";
import { LoginPage } from "./pages/LoginPage";
import { SearchPage } from "./pages/SearchPage";

const AppealsPage = lazy(() => import("./pages/AppealsPage").then((m) => ({ default: m.AppealsPage })));
const AuthCallbackPage = lazy(() => import("./pages/AuthCallbackPage").then((m) => ({ default: m.AuthCallbackPage })));
const BookingPage = lazy(() => import("./pages/BookingPage").then((m) => ({ default: m.BookingPage })));
const ParkingSpotsPage = lazy(() => import("./pages/ParkingSpotsPage").then((m) => ({ default: m.ParkingSpotsPage })));
const GateCameraPage = lazy(() => import("./pages/GateCameraPage").then((m) => ({ default: m.GateCameraPage })));
const HostPage = lazy(() => import("./pages/HostPage").then((m) => ({ default: m.HostPage })));
const ListingDetailPage = lazy(() => import("./pages/ListingDetailPage").then((m) => ({ default: m.ListingDetailPage })));
const DemoListingsPage = lazy(() => import("./pages/DemoListingsPage").then((m) => ({ default: m.DemoListingsPage })));
const MyBookingsPage = lazy(() => import("./pages/MyBookingsPage").then((m) => ({ default: m.MyBookingsPage })));
const SavedLotsPage = lazy(() => import("./pages/SavedLotsPage").then((m) => ({ default: m.SavedLotsPage })));
const ProfilePage = lazy(() => import("./pages/ProfilePage").then((m) => ({ default: m.ProfilePage })));

export function App() {
  return (
    <ErrorBoundary>
    <Suspense fallback={
      <div className="route-loading" role="status">
        <span className="spinner" aria-hidden="true" />
        {he.common.loading}
      </div>
    }>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/auth/callback" element={<AuthCallbackPage />} />
        {/* Public: the neighbourhood-lot demo works signed out and while auth is down. */}
        <Route element={<Layout />}>
          <Route path="/lot-demo" element={<ParkingSpotsPage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route path="/" element={<SearchPage />} />
          <Route path="/book" element={<BookingPage />} />
          <Route path="/parking/:listingId" element={<ListingDetailPage />} />
          <Route path="/bookings" element={<MyBookingsPage />} />
          <Route path="/routines" element={<Navigate to="/" replace />} />
          <Route path="/host" element={<HostPage />} />
          {import.meta.env.DEV && <Route path="/demo-listings" element={<DemoListingsPage />} />}
          <Route path="/host/camera" element={<GateCameraPage />} />
          <Route path="/host/spots" element={<Navigate to="/lot-demo" replace />} />
          <Route path="/chat" element={<Navigate to="/" replace />} />
          <Route path="/appeals" element={<AppealsPage />} />
          <Route path="/saved-lots" element={<SavedLotsPage />} />
          <Route path="/profile" element={<ProfilePage />} />
        </Route>
      </Routes>
    </Suspense>
    </ErrorBoundary>
  );
}
