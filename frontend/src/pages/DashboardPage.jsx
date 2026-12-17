import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ClipboardCheck,
  Cpu,
  Gauge,
  Play,
  Radio,
  RefreshCw,
  Users,
  WifiOff,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { extractErrorMessage, formatDateTime, formatNumber } from "../lib/formatters";
import { subscribeToRealtimeCollections } from "../lib/firebase";
import { useAuth } from "../context/AuthContext";
import { useMode } from "../context/ModeContext";
import {
  Card,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  PageHeader,
  RiskBadge,
  StatusBadge,
  ToastBanner,
} from "../components/ui/Primitives";

const DIST_COLORS = ["#059669", "#10B981", "#34D399", "#6EE7B7", "#A7F3D0"];

export default function DashboardPage() {
  const { operatingMode, isSimulation, triggerTick, injectAnomaly } = useMode();
  const { canEditOperations } = useAuth();

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);
  const [simBusy, setSimBusy] = useState(false);
  const [injectKind, setInjectKind] = useState("sudden_spike");

  const fetchDashboard = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      setError("");
      try {
        const res = await api.get("/dashboard", { params: { mode: operatingMode } });
        setData(res.data);
      } catch (err) {
        setError(extractErrorMessage(err, "Failed to load dashboard telemetry."));
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [operatingMode]
  );

  useEffect(() => {
    fetchDashboard(false);
    const interval = setInterval(() => fetchDashboard(true), isSimulation ? 6000 : 12000);
    const unsub = subscribeToRealtimeCollections(
      ["energy_readings", "anomaly_results", "alerts", "meters"],
      () => fetchDashboard(true)
    );
    return () => {
      clearInterval(interval);
      unsub();
    };
  }, [fetchDashboard, isSimulation]);

  const handleManualTick = async () => {
    setSimBusy(true);
    try {
      const res = await triggerTick();
      setNotice({
        type: "success",
        message: `Generated ${res.generated_readings} simulated readings and evaluated ${res.generated_anomalies} anomaly indicators.`,
      });
      await fetchDashboard(true);
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    } finally {
      setSimBusy(false);
    }
  };

  const handleInject = async () => {
    setSimBusy(true);
    try {
      const res = await injectAnomaly(injectKind);
      setNotice({
        type: "success",
        message: `Injected '${injectKind}' on ${res.meter_code} (Score ${formatNumber(res.anomaly_score, 2)} · ${res.risk_category || "Recorded"}).`,
      });
      await fetchDashboard(true);
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    } finally {
      setSimBusy(false);
    }
  };

  if (loading && !data) return <LoadingState />;
  if (error && !data) return <ErrorState message={error} onRetry={() => fetchDashboard(false)} />;

  const kpis = data?.kpis || {};
  const connectivityEntries = Object.entries(data?.connectivity_status || {});

  return (
    <div className="space-y-6">
      <PageHeader
        title="Grid Operations Dashboard"
        subtitle="Real-time electricity consumption, anomaly risk indicators, and smart meter fleet telemetry."
        badge={<DataSourceBadge mode={operatingMode} />}
        actions={
          <button
            type="button"
            onClick={() => fetchDashboard(false)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-xs font-medium text-[#17221D] hover:bg-[#ECFDF5]"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        }
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      {/* Simulation Mode Controls or Live Hardware Status Banner */}
      {isSimulation ? (
        <Card className="border-amber-200 bg-amber-50/50 p-4">
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="flex items-start gap-2.5">
              <Cpu className="mt-0.5 h-5 w-5 text-amber-700" />
              <div>
                <p className="text-sm font-semibold text-amber-950">
                  Simulation Mode Active — Virtual Grid Telemetry
                </p>
                <p className="text-xs text-amber-800">
                  All KPIs, charts, and alerts below reflect simulated meters (`SIM-*`) and never overwrite Live IoT hardware records.
                </p>
              </div>
            </div>
            {canEditOperations && (
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={simBusy}
                  onClick={handleManualTick}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#047857] disabled:opacity-60"
                >
                  <Play className="h-3.5 w-3.5" /> Step Simulation
                </button>
                <select
                  value={injectKind}
                  onChange={(e) => setInjectKind(e.target.value)}
                  className="rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs text-[#17221D]"
                >
                  <option value="sudden_spike">Sudden Consumption Spike</option>
                  <option value="unexplained_drop">Unexplained Usage Drop</option>
                  <option value="night_anomaly">Unusual Night-Time Load</option>
                  <option value="feeder_mismatch">Feeder vs Meter Mismatch</option>
                  <option value="comm_failure">Meter Communication Dropout</option>
                </select>
                <button
                  type="button"
                  disabled={simBusy}
                  onClick={handleInject}
                  className="rounded-lg border border-amber-400 bg-white px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-60"
                >
                  Inject Anomaly
                </button>
              </div>
            )}
          </div>
        </Card>
      ) : (
        <Card className="border-[#A7F3D0] bg-[#ECFDF5]/60 p-4">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-2.5">
              <Radio className="mt-0.5 h-5 w-5 text-[#059669]" />
              <div>
                <p className="text-sm font-semibold text-[#17221D]">
                  Live IoT Hardware Mode
                </p>
                <p className="text-xs text-[#4E6158]">
                  {data?.has_hardware_connectivity
                    ? "Receiving authenticated telemetry from registered ESP32 + PZEM-004T devices."
                    : "No active hardware ESP32 telemetry received yet. Artificial readings are strictly disabled in Live IoT Mode."}
                </p>
              </div>
            </div>
            <Link
              to="/iot-devices"
              className="inline-flex items-center rounded-lg border border-[#059669] bg-white px-3 py-1.5 text-xs font-semibold text-[#059669] hover:bg-[#ECFDF5]"
            >
              Manage ESP32 Devices
            </Link>
          </div>
        </Card>
      )}

      {/* 6 KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <KpiCard
          title="Total Consumers"
          value={formatNumber(kpis.total_consumers, 0)}
          subtitle={isSimulation ? "Simulated accounts" : "Registered accounts"}
          icon={Users}
        />
        <KpiCard
          title="Active Smart Meters"
          value={`${kpis.active_smart_meters ?? 0} / ${kpis.total_smart_meters ?? 0}`}
          subtitle="Online & warning units"
          icon={Gauge}
        />
        <KpiCard
          title="Total Energy (kWh)"
          value={formatNumber(kpis.total_energy_kwh, 2)}
          subtitle={isSimulation ? "Simulated kWh" : "Measured kWh"}
          icon={Zap}
        />
        <KpiCard
          title="Suspicious Usage Cases"
          value={formatNumber(kpis.suspicious_usage_cases, 0)}
          subtitle="Investigation indicators"
          icon={AlertTriangle}
          tone={kpis.suspicious_usage_cases > 0 ? "warning" : "default"}
        />
        <KpiCard
          title="Pending Inspections"
          value={formatNumber(kpis.pending_inspections, 0)}
          subtitle="Awaiting field review"
          icon={ClipboardCheck}
          tone={kpis.pending_inspections > 0 ? "warning" : "default"}
        />
        <KpiCard
          title="Offline Devices"
          value={formatNumber(kpis.offline_devices, 0)}
          subtitle="Missed heartbeats"
          icon={WifiOff}
          tone={kpis.offline_devices > 0 ? "danger" : "neutral"}
        />
      </div>

      {/* Primary Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#17221D]">
                Real-Time Consumption &amp; Normal vs Suspicious Usage
              </h2>
              <p className="text-xs text-[#5A6D63]">
                Hourly breakdown ({isSimulation ? "Simulated Energy" : "Measured Hardware Energy"})
              </p>
            </div>
            <Activity className="h-4 w-4 text-[#059669]" />
          </div>
          {data?.consumption_series?.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.consumption_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#5A6D63" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#5A6D63" }} unit=" kWh" />
                  <Tooltip />
                  <Area
                    type="monotone"
                    dataKey="normal_kwh"
                    name="Normal Usage (kWh)"
                    stackId="1"
                    stroke="#059669"
                    fill="#A7F3D0"
                  />
                  <Area
                    type="monotone"
                    dataKey="suspicious_kwh"
                    name="Suspicious Indicator (kWh)"
                    stackId="1"
                    stroke="#D97706"
                    fill="#FDE68A"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState
              title="No consumption time-series yet"
              description={
                isSimulation
                  ? "Trigger a simulation tick to begin generating load curves."
                  : "Waiting for registered ESP32 hardware devices to transmit PZEM-004T readings."
              }
            />
          )}
        </Card>

        <Card className="p-5">
          <h2 className="text-sm font-semibold text-[#17221D]">
            Consumption Distribution
          </h2>
          <p className="mb-4 text-xs text-[#5A6D63]">Share by tariff connection type</p>
          {data?.consumption_distribution?.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.consumption_distribution}
                    dataKey="kwh"
                    nameKey="category"
                    cx="50%"
                    cy="50%"
                    innerRadius={55}
                    outerRadius={88}
                    paddingAngle={2}
                  >
                    {data.consumption_distribution.map((entry, idx) => (
                      <Cell key={entry.category} fill={DIST_COLORS[idx % DIST_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(val) => `${formatNumber(val, 2)} kWh`} />
                </PieChart>
              </ResponsiveContainer>
              <div className="-mt-6 flex flex-wrap justify-center gap-3 text-xs">
                {data.consumption_distribution.map((d, idx) => (
                  <span key={d.category} className="inline-flex items-center gap-1.5 text-[#4E6158]">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: DIST_COLORS[idx % DIST_COLORS.length] }}
                    />
                    {d.category}
                  </span>
                ))}
              </div>
            </div>
          ) : (
            <EmptyState
              title="No distribution data"
              description="Distribution populates once energy readings arrive."
            />
          )}
        </Card>
      </div>

      {/* Daily Trend + Top Consumers + Meter Connectivity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-[#17221D]">Daily Consumption Summary</h2>
          <p className="mb-4 text-xs text-[#5A6D63]">Aggregate kWh per day</p>
          {data?.daily_series?.length > 0 ? (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.daily_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                  <XAxis dataKey="day" tick={{ fontSize: 11, fill: "#5A6D63" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#5A6D63" }} />
                  <Tooltip />
                  <Bar dataKey="kwh" name="Energy (kWh)" fill="#059669" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No daily records" description="Waiting for readings." />
          )}
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#17221D]">Top Consumers by Usage</h2>
            <Link to="/consumers" className="text-xs font-medium text-[#059669] hover:underline">
              All consumers
            </Link>
          </div>
          {data?.top_consumers?.length > 0 ? (
            <div className="space-y-3">
              {data.top_consumers.map((c) => (
                <Link
                  key={c.consumer_id}
                  to={`/consumers/${c.consumer_id}`}
                  className="flex items-center justify-between rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-3 transition-colors hover:border-[#059669] hover:bg-[#ECFDF5]"
                >
                  <div>
                    <p className="text-xs font-semibold text-[#17221D]">{c.full_name}</p>
                    <p className="text-[11px] text-[#5A6D63]">
                      {c.consumer_code} · {c.connection_type}
                    </p>
                  </div>
                  <span className="text-xs font-semibold text-[#059669]">
                    {formatNumber(c.energy_kwh, 2)} kWh
                  </span>
                </Link>
              ))}
            </div>
          ) : (
            <EmptyState title="No consumer usage yet" description="No active consumption recorded in this mode." />
          )}
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#17221D]">Meter Connectivity Status</h2>
            <Link to="/meters" className="text-xs font-medium text-[#059669] hover:underline">
              Fleet view
            </Link>
          </div>
          <div className="space-y-3">
            {connectivityEntries.map(([st, count]) => (
              <div
                key={st}
                className="flex items-center justify-between rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] px-3.5 py-2.5"
              >
                <StatusBadge status={st} />
                <span className="text-sm font-semibold text-[#17221D]">{count}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Recent Suspicious Activity & Latest Alerts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#17221D]">Recent Suspicious Usage Indicators</h2>
              <p className="text-xs text-[#5A6D63]">Requires field verification before enforcement</p>
            </div>
            <Link to="/theft-detection" className="text-xs font-medium text-[#059669] hover:underline">
              Investigate all
            </Link>
          </div>
          {data?.recent_suspicious?.length > 0 ? (
            <div className="space-y-2.5">
              {data.recent_suspicious.map((item) => (
                <Link
                  key={item.id}
                  to={`/theft-detection/${item.id}`}
                  className="flex items-center justify-between rounded-lg border border-[#E5EAE7] p-3 hover:bg-[#ECFDF5]/60"
                >
                  <div>
                    <p className="text-xs font-semibold text-[#17221D]">
                      {item.meter_code} · {item.anomaly_type}
                    </p>
                    <p className="text-[11px] text-[#5A6D63]">
                      {item.consumer_name} · {formatDateTime(item.detected_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium text-[#4E6158]">
                      Score {formatNumber(item.anomaly_score, 2)}
                    </span>
                    <RiskBadge risk={item.risk_category} />
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No suspicious usage indicators"
              description="All evaluated readings are currently within normal patterns."
            />
          )}
        </Card>

        <Card className="p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#17221D]">Latest System Alerts</h2>
              <p className="text-xs text-[#5A6D63]">Operational &amp; anomaly notifications</p>
            </div>
            <Link to="/alerts" className="text-xs font-medium text-[#059669] hover:underline">
              Alerts Center
            </Link>
          </div>
          {data?.latest_alerts?.length > 0 ? (
            <div className="space-y-2.5">
              {data.latest_alerts.map((al) => (
                <div
                  key={al.id}
                  className="flex items-start justify-between gap-3 rounded-lg border border-[#E5EAE7] p-3"
                >
                  <div>
                    <p className="text-xs font-semibold text-[#17221D]">{al.title}</p>
                    <p className="text-[11px] text-[#5A6D63]">
                      {al.category} · {formatDateTime(al.created_at)}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <RiskBadge risk={al.priority} />
                    <StatusBadge status={al.is_resolved ? "Resolved" : "Pending"} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No alerts in queue" description="System notifications will appear here." />
          )}
        </Card>
      </div>
    </div>
  );
}
