import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import TheftDetectionPage from "../pages/TheftDetectionPage";
import { api } from "../lib/api";

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "1", email: "operator@gridguard.ai", role: "Operator" },
    canEditOperations: true,
    canInvestigate: true,
  }),
}));

vi.mock("../context/ModeContext", () => ({
  useMode: () => ({
    operatingMode: "simulation",
  }),
}));

describe("TheftDetectionPage", () => {
  it("renders anomaly investigation table and non-accusatory policy", async () => {
    vi.spyOn(api, "get").mockImplementation((url) => {
      if (url === "/anomalies/ml/status") {
        return Promise.resolve({
          data: {
            model_version: "iforest-20261217",
            is_ml_trained: true,
            active_inference_mode: "isolation_forest",
            training_samples: 384,
            min_required_samples: 30,
          },
        });
      }
      return Promise.resolve({
        data: {
          summary: {
            total_detected: 2,
            high_risk: 1,
            medium_risk: 1,
            resolved: 0,
            pending: 2,
          },
          items: [
            {
              id: "a1",
              meter_id: "m1",
              meter_code: "SIM-MTR-002",
              consumer_name: "GreenLeaf Cold Storage",
              consumer_code: "SIM-CON-102",
              anomaly_type: "Sudden Consumption Surge",
              risk_category: "High",
              anomaly_score: 0.84,
              detected_at: "2026-12-17T08:00:00Z",
              review_status: "Pending",
              investigation_notes: "",
            },
          ],
        },
      });
    });

    render(
      <MemoryRouter>
        <TheftDetectionPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("SIM-MTR-002")).toBeInTheDocument();
    });
    expect(screen.getByText("Sudden Consumption Surge")).toBeInTheDocument();
    expect(screen.getByText(/NOT theft probabilities/i)).toBeInTheDocument();
  });
});
