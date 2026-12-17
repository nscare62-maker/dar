import React, { useCallback, useEffect, useState } from "react";
import { Download } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { extractErrorMessage, formatNumber } from "../lib/formatters";
import { useMode } from "../context/ModeContext";
import {
  Card,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  PageHeader,
} from "../components/ui/Primitives";

const PIE_COLORS = ["#059669", "#F59E0B", "#DC2626"];

export default function AnalyticsPage() {
  const { operatingMode } = useMode();
  const [period, setPeriod] = useState("daily");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchAnalytics = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/analytics", {
        params: {
          mode: operatingMode,
          period,
          date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
          date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
        },
      });
      setData(res.data);
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to load analytics."));
    } finally {
      setLoading(false);
    }
  }, [operatingMode, period, dateFrom, dateTo]);

  useEffect(() => {
    fetchAnalytics();
  }, [fetchAnalytics]);

  const handleExportCsv = async () => {
    const res = await api.get("/reports/export", {
      params: {
        report_type: period === "weekly" ? "weekly" : period === "monthly" ? "monthly" : "daily",
        format: "csv",
        mode: operatingMode,
      },
      responseType: "blob",
    });
    const url = window.URL.createObjectURL(res.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = `gridguard_analytics_${period}_${operatingMode}.csv`;
    link.click();
    window.URL.revokeObjectURL(url);
  };

  if (loading && !data) return <LoadingState />;
  if (error && !data) return <ErrorState message={error} onRetry={fetchAnalytics} />;

  const summary = data?.summary || {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Energy & Anomaly Analytics"
        subtitle="Clear separation of measured hardware energy, simulated energy, and feeder-based loss estimates."
        badge={<DataSourceBadge mode={operatingMode} />}
        actions={
          <button
            type="button"
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#047857]"
          >
            <Download className="h-4 w-4" /> Export CSV
          </button>
        }
      />

      {/* Period & Date Filters */}
      <Card className="p-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="inline-flex rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-0.5">
            {["daily", "weekly", "monthly", "yearly"].map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPeriod(p)}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold capitalize ${
                  period === p ? "bg-[#059669] text-white" : "text-[#4E6158] hover:text-[#17221D]"
                }`}
              >
                {p}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="rounded-lg border border-[#E5EAE7] px-3 py-1.5 text-xs"
            />
            <span className="text-xs text-[#5A6D63]">to</span>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="rounded-lg border border-[#E5EAE7] px-3 py-1.5 text-xs"
            />
          </div>
        </div>
      </Card>

      {/* Energy Classification KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <KpiCard
          title={`Total ${data?.energy_classification === "simulated" ? "Simulated" : "Measured"} Energy`}
          value={`${formatNumber(summary.total_energy_kwh, 2)} kWh`}
          subtitle={summary.energy_source_note}
        />
        <KpiCard
          title="Upstream Feeder Energy"
          value={summary.has_feeder_inputs ? `${formatNumber(summary.total_feeder_kwh, 2)} kWh` : "Not Available"}
          subtitle={summary.has_feeder_inputs ? "Feeder reference active" : "Requires feeder meter inputs"}
          tone="neutral"
        />
        <KpiCard
          title="Estimated Energy Loss / Discrepancy"
          value={summary.has_feeder_inputs ? `${formatNumber(summary.estimated_loss_kwh, 2)} kWh (${summary.estimated_loss_percent}%)` : "Unavailable"}
          subtitle={summary.estimated_loss_note}
          tone={summary.has_feeder_inputs ? "warning" : "neutral"}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-1 text-sm font-semibold text-[#17221D]">
            {period.toUpperCase()} Consumption &amp; Estimated Feeder Loss
          </h2>
          <p className="mb-4 text-xs text-[#5A6D63]">Classification: {data?.energy_classification}</p>
          {data?.time_series?.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.time_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                  <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#5A6D63" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#5A6D63" }} />
                  <Tooltip />
                  <Bar dataKey="energy_kwh" name="Consumer Energy (kWh)" fill="#059669" radius={[4, 4, 0, 0]} />
                  {summary.has_feeder_inputs && (
                    <Bar dataKey="estimated_loss_kwh" name="Estimated Loss (kWh)" fill="#D97706" radius={[4, 4, 0, 0]} />
                  )}
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No period telemetry" description="No readings found in this timeframe." />
          )}
        </Card>

        <Card className="p-5">
          <h2 className="mb-1 text-sm font-semibold text-[#17221D]">Peak Consumption Hours</h2>
          <p className="mb-4 text-xs text-[#5A6D63]">Average load profile across 24-hour cycle</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.peak_hours || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                <XAxis dataKey="hour" tick={{ fontSize: 10, fill: "#5A6D63" }} />
                <YAxis tick={{ fontSize: 11, fill: "#5A6D63" }} />
                <Tooltip />
                <Area type="monotone" dataKey="avg_kwh" name="Avg kWh" stroke="#059669" fill="#A7F3D0" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#17221D]">Consumer-Wise Comparison</h2>
          {data?.consumer_comparison?.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.consumer_comparison} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="energy_kwh" name="Energy (kWh)" fill="#059669" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No consumer comparison data" description="No consumer readings yet." />
          )}
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#17221D]">Meter-Wise Comparison</h2>
          {data?.meter_comparison?.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.meter_comparison}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                  <XAxis dataKey="meter_code" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="energy_kwh" name="Energy (kWh)" fill="#10B981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No meter comparison data" description="No meter readings yet." />
          )}
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#17221D]">Anomaly Trends</h2>
          {data?.anomaly_trends?.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.anomaly_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="Critical" stroke="#DC2626" strokeWidth={2} />
                  <Line type="monotone" dataKey="High" stroke="#EA580C" strokeWidth={2} />
                  <Line type="monotone" dataKey="Medium" stroke="#D97706" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState title="No anomaly trend points" description="No flagged readings in timeframe." />
          )}
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#17221D]">Normal vs Suspicious Pattern Distribution</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data?.pattern_distribution || []}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={52}
                  outerRadius={84}
                >
                  {(data?.pattern_distribution || []).map((entry, idx) => (
                    <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </div>
  );
}
