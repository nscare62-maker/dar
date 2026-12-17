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
import {
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from "../components/ui/Primitives";

export default function ConsumerDetailPage() {
  const { consumerId } = useParams();
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get(`/consumers/${consumerId}`);
      setDetail(data);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load consumer profile."));
    } finally {
      setLoading(false);
    }
  }, [consumerId]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const c = detail.consumer;
  const chartData = (detail.readings || []).map((r) => ({
    time: formatShortTime(r.recorded_at),
    interval_kwh: r.interval_kwh ?? r.power_w / 1000,
    power_w: r.power_w,
  }));

  return (
    <div className="space-y-6">
      <div className="text-xs font-medium text-[#059669]">
        <Link to="/consumers" className="inline-flex items-center gap-1 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Consumers
        </Link>
      </div>

      <PageHeader
        title={`${c.full_name} (${c.consumer_code})`}
        subtitle={`${c.connection_type} · ${c.tariff_category} · ${c.address}`}
        badge={<StatusBadge status={c.account_status} />}
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <Card className="p-4">
          <p className="text-xs text-[#5A6D63]">Email</p>
          <p className="mt-1 truncate text-sm font-semibold">{c.email}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-[#5A6D63]">Contact Number</p>
          <p className="mt-1 text-sm font-semibold">{c.contact_number}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-[#5A6D63]">Assigned Meter</p>
          <p className="mt-1 text-sm font-semibold text-[#059669]">
            {c.meter_id ? <Link to={`/meters/${c.meter_id}`} className="hover:underline">{c.meter_code}</Link> : "Unassigned"}
          </p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-[#5A6D63]">Registration Date</p>
          <p className="mt-1 text-sm font-semibold">{c.registration_date}</p>
        </Card>
      </div>

      <Card className="p-5">
        <h2 className="mb-3 text-sm font-semibold text-[#17221D]">Consumer Energy History</h2>
        {chartData.length > 0 ? (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#5A6D63" }} />
                <YAxis tick={{ fontSize: 11, fill: "#5A6D63" }} unit=" kWh" />
                <Tooltip />
                <Area type="monotone" dataKey="interval_kwh" name="Energy (kWh)" stroke="#059669" fill="#A7F3D0" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyState title="No consumption history" description="No readings recorded for this consumer yet." />
        )}
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#17221D]">Associated Alerts</h2>
          {detail.alerts?.length > 0 ? (
            <div className="space-y-2.5">
              {detail.alerts.map((al) => (
                <div key={al.id} className="flex items-center justify-between rounded-lg border border-[#E5EAE7] p-3 text-xs">
                  <div>
                    <p className="font-semibold text-[#17221D]">{al.title}</p>
                    <p className="text-[#5A6D63]">{formatDateTime(al.created_at)}</p>
                  </div>
                  <RiskBadge risk={al.priority} />
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[#5A6D63]">No alerts linked to this consumer.</p>
          )}
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#17221D]">AI Anomaly Indicators</h2>
          {detail.anomalies?.length > 0 ? (
            <div className="space-y-2.5">
              {detail.anomalies.map((an) => (
                <Link
                  key={an.id}
                  to={`/theft-detection/${an.id}`}
                  className="flex items-center justify-between rounded-lg border border-[#E5EAE7] p-3 text-xs hover:bg-[#ECFDF5]"
                >
                  <div>
                    <p className="font-semibold text-[#17221D]">{an.anomaly_type}</p>
                    <p className="text-[#5A6D63]">Score {formatNumber(an.anomaly_score, 2)} · {formatDateTime(an.detected_at)}</p>
                  </div>
                  <RiskBadge risk={an.risk_category} />
                </Link>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[#5A6D63]">No anomalies detected for this consumer.</p>
          )}
        </Card>
      </div>
    </div>
  );
}
