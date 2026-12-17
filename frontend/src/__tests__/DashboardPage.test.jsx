import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import DashboardPage from "../pages/DashboardPage";
import { api } from "../lib/api";

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "1", email: "admin@gridguard.ai", role: "Admin", full_name: "Admin" },
    canEditOperations: true,
    canInvestigate: true,
    isAdmin: true,
  }),
}));

vi.mock("../context/ModeContext", () => ({
  useMode: () => ({
    operatingMode: "iot",
    isSimulation: false,
    triggerTick: vi.fn(),
    injectAnomaly: vi.fn(),
  }),
}));

describe("DashboardPage in Live IoT Mode", () => {
  it("displays empty hardware waiting message when no ESP32 device has connected", async () => {
    vi.spyOn(api, "get").mockResolvedValueOnce({
      data: {
        operating_mode: "iot",
        has_hardware_connectivity: false,
        kpis: {
          total_consumers: 0,
          active_smart_meters: 0,
          total_smart_meters: 0,
          total_energy_kwh: 0,
          suspicious_usage_cases: 0,
          pending_inspections: 0,
          offline_devices: 0,
        },
        consumption_series: [],
        daily_series: [],
        top_consumers: [],
        consumption_distribution: [],
        connectivity_status: { Online: 0, Warning: 0, Offline: 0, Maintenance: 0 },
        recent_suspicious: [],
        latest_alerts: [],
      },
    });

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/No active hardware ESP32 telemetry received yet/i)).toBeInTheDocument();
    });
    expect(screen.getByText("Live Hardware IoT")).toBeInTheDocument();
  });
});
