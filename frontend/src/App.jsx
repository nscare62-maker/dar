import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ModeProvider } from "./context/ModeContext";
import AppShell from "./components/layout/AppShell";
import { LoadingState } from "./components/ui/Primitives";
import LoginPage from "./pages/LoginPage";
import DashboardPage from "./pages/DashboardPage";
import LiveMonitoringPage from "./pages/LiveMonitoringPage";
import MeterDetailPage from "./pages/MeterDetailPage";
import TheftDetectionPage from "./pages/TheftDetectionPage";
import AnomalyDetailPage from "./pages/AnomalyDetailPage";
import ConsumersPage from "./pages/ConsumersPage";
import ConsumerDetailPage from "./pages/ConsumerDetailPage";
import SmartMetersPage from "./pages/SmartMetersPage";
import AlertsCenterPage from "./pages/AlertsCenterPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import ReportsPage from "./pages/ReportsPage";
import MapViewPage from "./pages/MapViewPage";
import InspectionsPage from "./pages/InspectionsPage";
import IoTDevicesPage from "./pages/IoTDevicesPage";
import SettingsPage from "./pages/SettingsPage";

function ProtectedRoutes() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAFCFB] p-6">
        <div className="w-full max-w-md">
          <LoadingState label="Verifying GRIDGUARD AI session..." />
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  return (
    <ModeProvider>
      <Routes>
        <Route path="/login" element={<Navigate to="/" replace />} />
        <Route element={<AppShell />}>
          <Route index element={<DashboardPage />} />
          <Route path="/live-monitoring" element={<LiveMonitoringPage />} />
          <Route path="/theft-detection" element={<TheftDetectionPage />} />
          <Route path="/theft-detection/:anomalyId" element={<AnomalyDetailPage />} />
          <Route path="/consumers" element={<ConsumersPage />} />
          <Route path="/consumers/:consumerId" element={<ConsumerDetailPage />} />
          <Route path="/meters" element={<SmartMetersPage />} />
          <Route path="/meters/:meterId" element={<MeterDetailPage />} />
          <Route path="/alerts" element={<AlertsCenterPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/map" element={<MapViewPage />} />
          <Route path="/inspections" element={<InspectionsPage />} />
          <Route path="/iot-devices" element={<IoTDevicesPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </ModeProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <ProtectedRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
