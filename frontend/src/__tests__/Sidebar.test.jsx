import React from "react";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import Sidebar, { NAV_ITEMS } from "../components/layout/Sidebar";

describe("Sidebar Navigation", () => {
  it("renders GRIDGUARD AI brand and all 12 navigation items", () => {
    render(
      <MemoryRouter>
        <Sidebar mobileOpen={false} onCloseMobile={() => {}} />
      </MemoryRouter>
    );

    expect(screen.getByText("GRIDGUARD")).toBeInTheDocument();
    expect(NAV_ITEMS).toHaveLength(12);
    NAV_ITEMS.forEach((item) => {
      expect(screen.getByText(item.label)).toBeInTheDocument();
    });
    expect(
      screen.getByText(/never confirm electricity theft/i)
    ).toBeInTheDocument();
  });
});
