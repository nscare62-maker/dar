import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { extractErrorMessage, formatDateTime, formatNumber, formatShortTime } from "../lib/formatters";
import { useMode } from "../context/ModeContext";
import {
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from "../components/ui/Primitives";

export default function MeterDetailPage() {
  const { meterId } = useParams();
  const { operatingMode } = useMode();
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get(`/meters/${meterId}`, { params: { mode: operatingMode } });
      setDetail(data);
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to load meter details."));
    } finally {
      setLoading(false);
    }
  }, [meterId, operatingMode]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const m = detail.meter;
  const chartData = (detail.readings || []).map((r) => ({
    time: formatShortTime(r.recorded_at),
    interval_kwh: r.interval_kwh ?? r.power_w / 1000,
    feeder_kwh: r.feeder_energy_kwh,
    voltage: r.voltage,
  }));

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2 text-xs font-medium text-[#059669]">
        <Link to="/live-monitoring" className="inline-flex items-center gap-1 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Live Monitoring
        </Link>
      </div>

      <PageHeader
        title={`Smart Meter ${m.meter_code}`}
        subtitle={`Consumer: ${m.consumer_name || "Unassigned"} · Firmware ${m.firmware_version}`}
        badge={<StatusBadge status={m.status} />}
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <p className="text-xs text-[#5A6D63]">Communication Failures</p>
          <p className="mt-1 text-xl font-semibold">{m.communication_failures}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-[#5A6D63]">Missing Readings</p>
          <p className="mt-1 text-xl font-semibold">{m.missing_readings_count}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-[#5A6D63]">Last Communication</p>
          <p className="mt-1 text-sm font-semibold">{formatDateTime(m.last_communication_at)}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-[#5A6D63]">Coordinates</p>
          <p className="mt-1 text-sm font-semibold">
            {m.latitude !== null && m.longitude !== null
              ? `${m.latitude}, ${m.longitude}`
              : "Not configured"}
          </p>
        </Card>
      </div>

      <Card className="p-5">
        <h2 className="mb-1 text-sm font-semibold text-[#17221D]">
          Historical Energy &amp; Feeder Comparison
        </h2>
        <p className="mb-4 text-xs text-[#5A6D63]">
          Interval energy (kWh) compared with upstream feeder share when available
        </p>
        {chartData.length > 0 ? (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#5A6D63" }} />
                <YAxis tick={{ fontSize: 11, fill: "#5A6D63" }} />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey="interval_kwh"
                  name="Meter Interval (kWh)"
                  stroke="#059669"
                  fill="#A7F3D0"
                />
                <Area
                  type="monotone"
                  dataKey="feeder_kwh"
                  name="Upstream Feeder Share (kWh)"
                  stroke="#4E6158"
                  fill="#E5EAE7"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyState title="No historical telemetry" description="No readings recorded for this meter yet." />
        )}
      </Card>

      <Card className="overflow-hidden">
        <div className="border-b border-[#E5EAE7] px-5 py-3.5">
          <h2 className="text-sm font-semibold text-[#17221D]">Anomaly Indicator History</h2>
        </div>
        {detail.anomalies?.length > 0 ? (
          <div className="divide-y divide-[#E5EAE7]">
            {detail.anomalies.map((a) => (
              <Link
                key={a.id}
                to={`/theft-detection/${a.id}`}
                className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 hover:bg-[#FAFCFB]"
              >
                <div>
                  <p className="text-xs font-semibold text-[#17221D]">{a.anomaly_type}</p>
                  <p className="text-[11px] text-[#5A6D63]">{a.detection_reason}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-[#4E6158]">{formatNumber(a.anomaly_score, 2)}</span>
                  <RiskBadge risk={a.risk_category} />
                  <StatusBadge status={a.review_status} />
                </div>
              </Link>
            ))}
          </div>
        ) : (
          <div className="p-6 text-center text-xs text-[#5A6D63]">No anomalies flagged on this meter.</div>
        )}
      </Card>
    </div>
  );
}
