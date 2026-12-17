import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, Radio, RefreshCw, Search } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { extractErrorMessage, formatDateTime, formatNumber, formatShortTime } from "../lib/formatters";
import { isFirebaseConfigured, subscribeToRealtimeCollections } from "../lib/firebase";
import { useMode } from "../context/ModeContext";
import {
  Card,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/ui/Primitives";

export default function LiveMonitoringPage() {
  const { operatingMode, isSimulation } = useMode();
  const [meters, setMeters] = useState([]);
  const [readings, setReadings] = useState([]);
  const [latestByMeter, setLatestByMeter] = useState([]);
  const [selectedMeterId, setSelectedMeterId] = useState("");
  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchLive = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      setError("");
      try {
        const [mRes, rRes] = await Promise.all([
          api.get("/meters", { params: { mode: operatingMode } }),
          api.get("/readings", {
            params: {
              mode: operatingMode,
              meter_id: selectedMeterId || undefined,
              search: search.trim() || undefined,
              date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
              date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
              limit: 80,
            },
          }),
        ]);
        setMeters(mRes.data.items || []);
        setReadings(rRes.data.items || []);
        setLatestByMeter(rRes.data.latest_by_meter || []);
      } catch (err) {
        setError(extractErrorMessage(err, "Failed to load live telemetry."));
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [operatingMode, selectedMeterId, search, dateFrom, dateTo]
  );

  useEffect(() => {
    fetchLive(false);
    const poll = setInterval(() => fetchLive(true), isSimulation ? 5000 : 8000);
    const unsub = subscribeToRealtimeCollections(["energy_readings", "meters"], () =>
      fetchLive(true)
    );
    return () => {
      clearInterval(poll);
      unsub();
    };
  }, [fetchLive, isSimulation]);

  const chartData = [...readings]
    .slice(0, 30)
    .reverse()
    .map((r) => ({
      time: formatShortTime(r.recorded_at),
      power_w: r.power_w,
      voltage: r.voltage,
    }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Live Telemetry Monitoring"
        subtitle={
          isFirebaseConfigured
            ? "Subscribed via Cloud Firestore real-time listeners with automatic polling fallback."
            : "Live polling telemetry stream with strict Simulation vs Hardware IoT separation."
        }
        badge={<DataSourceBadge mode={operatingMode} />}
        actions={
          <button
            type="button"
            onClick={() => fetchLive(false)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-xs font-medium text-[#17221D] hover:bg-[#ECFDF5]"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Sync Stream
          </button>
        }
      />

      {/* Filter Bar */}
      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A6D63]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search consumer or meter ID..."
              className="w-full rounded-lg border border-[#E5EAE7] py-2 pl-9 pr-3 text-sm focus:border-[#059669] focus:outline-none"
            />
          </div>
          <select
            value={selectedMeterId}
            onChange={(e) => setSelectedMeterId(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm focus:border-[#059669] focus:outline-none"
          >
            <option value="">All Meters in Mode</option>
            {meters.map((m) => (
              <option key={m.id} value={m.id}>
                {m.meter_code} ({m.status})
              </option>
            ))}
          </select>
          <input
            type="datetime-local"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="Date range start"
            className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm focus:border-[#059669] focus:outline-none"
          />
          <input
            type="datetime-local"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label="Date range end"
            className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm focus:border-[#059669] focus:outline-none"
          />
        </div>
      </Card>

      {loading && readings.length === 0 ? (
        <LoadingState label="Connecting to telemetry stream..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => fetchLive(false)} />
      ) : latestByMeter.length === 0 ? (
        <EmptyState
          title={
            isSimulation
              ? "No simulated readings match your filter"
              : "Waiting for Hardware IoT Readings"
          }
          description={
            isSimulation
              ? "Adjust your date/search filters or run a simulation tick from the Dashboard."
              : "Live IoT Mode never displays simulated data. Connect an authenticated ESP32 + PZEM-004T device to POST /api/v1/iot/readings to stream real measurements here."
          }
          action={
            !isSimulation && (
              <Link
                to="/iot-devices"
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857]"
              >
                <Radio className="h-4 w-4" /> Register ESP32 Hardware
              </Link>
            )
          }
        />
      ) : (
        <>
          {/* Interactive Voltage & Power Chart */}
          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-[#17221D]">
                  Live Power (W) &amp; Line Voltage (V)
                </h2>
                <p className="text-xs text-[#5A6D63]">
                  Latest 30 telemetry frames ({isSimulation ? "Simulated" : "Hardware Measured"})
                </p>
              </div>
              <Activity className="h-4 w-4 text-[#059669]" />
            </div>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                  <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#5A6D63" }} />
                  <YAxis yAxisId="left" tick={{ fontSize: 11, fill: "#059669" }} unit=" W" />
                  <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11, fill: "#4E6158" }} unit=" V" />
                  <Tooltip />
                  <Line
                    yAxisId="left"
                    type="monotone"
                    dataKey="power_w"
                    name="Power (W)"
                    stroke="#059669"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    yAxisId="right"
                    type="monotone"
                    dataKey="voltage"
                    name="Voltage (V)"
                    stroke="#334155"
                    strokeWidth={1.6}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>

          {/* Latest Meter Snapshots Table */}
          <Card className="overflow-hidden">
            <div className="border-b border-[#E5EAE7] px-5 py-3.5">
              <h2 className="text-sm font-semibold text-[#17221D]">
                Latest Meter Telemetry Snapshot ({latestByMeter.length} meters)
              </h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#E5EAE7] bg-[#FAFCFB] text-xs font-semibold uppercase tracking-wider text-[#5A6D63]">
                  <tr>
                    <th className="px-4 py-3">Meter ID</th>
                    <th className="px-4 py-3">Consumer</th>
                    <th className="px-4 py-3">Voltage (V)</th>
                    <th className="px-4 py-3">Current (A)</th>
                    <th className="px-4 py-3">Power (W)</th>
                    <th className="px-4 py-3">Energy (kWh)</th>
                    <th className="px-4 py-3">Power Factor</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Last Seen</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5EAE7]">
                  {latestByMeter.map((r) => (
                    <tr key={r.id} className="hover:bg-[#FAFCFB]">
                      <td className="px-4 py-3 font-semibold text-[#059669]">
                        <Link to={`/meters/${r.meter_id}`} className="hover:underline">
                          {r.meter_code}
                        </Link>
                      </td>
                      <td className="px-4 py-3 text-xs text-[#17221D]">
                        <div className="font-medium">{r.consumer_name}</div>
                        <div className="text-[#5A6D63]">{r.consumer_code || "Feeder Node"}</div>
                      </td>
                      <td className="px-4 py-3 text-xs">{formatNumber(r.voltage, 1)} V</td>
                      <td className="px-4 py-3 text-xs">{formatNumber(r.current_amp, 2)} A</td>
                      <td className="px-4 py-3 text-xs font-medium">{formatNumber(r.power_w, 1)} W</td>
                      <td className="px-4 py-3 text-xs">{formatNumber(r.energy_kwh, 3)} kWh</td>
                      <td className="px-4 py-3 text-xs">
                        {r.power_factor !== null && r.power_factor !== undefined
                          ? formatNumber(r.power_factor, 2)
                          : "—"}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={r.connection_status} />
                      </td>
                      <td className="px-4 py-3 text-xs text-[#5A6D63]">
                        {formatDateTime(r.last_communication_at || r.recorded_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
