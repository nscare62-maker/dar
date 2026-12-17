import React from "react";
import { render, screen } from "@testing-library/react";
import { DataSourceBadge, EmptyState, KpiCard, RiskBadge, StatusBadge } from "../components/ui/Primitives";

describe("UI Primitives & Badges", () => {
  it("renders distinct Simulation vs Live IoT mode badges", () => {
    const { rerender } = render(<DataSourceBadge mode="simulation" />);
    expect(screen.getByText("Simulated Data")).toBeInTheDocument();

    rerender(<DataSourceBadge mode="iot" />);
    expect(screen.getByText("Live Hardware IoT")).toBeInTheDocument();
  });

  it("renders RiskBadge, StatusBadge, KpiCard, and EmptyState cleanly", () => {
    render(
      <div>
        <KpiCard title="Active Smart Meters" value="9 / 10" subtitle="Online units" />
        <RiskBadge risk="High" />
        <StatusBadge status="Online" />
        <EmptyState title="Waiting for Hardware" description="No device connected." />
      </div>
    );

    expect(screen.getByText("Active Smart Meters")).toBeInTheDocument();
    expect(screen.getByText("9 / 10")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("Online")).toBeInTheDocument();
    expect(screen.getByText("Waiting for Hardware")).toBeInTheDocument();
  });
});
