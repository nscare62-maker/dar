import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../lib/api";
import { useAuth } from "./AuthContext";

const ModeContext = createContext(null);

export function ModeProvider({ children }) {
  const { user } = useAuth();
  const [simSettings, setSimSettings] = useState({
    operating_mode: "simulation",
    auto_generate: true,
    interval_seconds: 5,
    anomaly_probability: 0.12,
    disconnect_probability: 0.04,
    feeder_loss_ratio: 0.035,
    active_scenario: "normal_mixed",
  });
  const [modeLoading, setModeLoading] = useState(false);

  const refreshSettings = useCallback(async () => {
    if (!user) return;
    try {
      const { data } = await api.get("/simulation/settings");
      setSimSettings(data);
    } catch {
      // keep existing settings on transient failure
    }
  }, [user]);

  useEffect(() => {
    refreshSettings();
  }, [refreshSettings]);

  const updateSettings = async (patch) => {
    setModeLoading(true);
    try {
      const { data } = await api.patch("/simulation/settings", patch);
      setSimSettings(data);
      return data;
    } finally {
      setModeLoading(false);
    }
  };

  const setOperatingMode = async (mode) => {
    return updateSettings({ operating_mode: mode });
  };

  const triggerTick = async () => {
    const { data } = await api.post("/simulation/tick");
    return data;
  };

  const injectAnomaly = async (anomalyKind, meterId = null) => {
    const { data } = await api.post("/simulation/inject", {
      anomaly_kind: anomalyKind,
      meter_id: meterId,
    });
    return data;
  };

  return (
    <ModeContext.Provider
      value={{
        operatingMode: simSettings.operating_mode,
        isSimulation: simSettings.operating_mode === "simulation",
        simSettings,
        modeLoading,
        refreshSettings,
        updateSettings,
        setOperatingMode,
        triggerTick,
        injectAnomaly,
      }}
    >
      {children}
    </ModeContext.Provider>
  );
}

export function useMode() {
  const ctx = useContext(ModeContext);
  if (!ctx) throw new Error("useMode must be used inside ModeProvider");
  return ctx;
}
