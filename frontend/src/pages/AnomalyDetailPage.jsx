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
  ErrorState,
  LoadingState,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from "../components/ui/Primitives";

export default function AnomalyDetailPage() {
  const { anomalyId } = useParams();
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get(`/anomalies/${anomalyId}`);
      setDetail(data);
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to load anomaly details."));
    } finally {
      setLoading(false);
    }
  }, [anomalyId]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const a = detail.anomaly;
  const trigger = detail.trigger_reading;
  const chartData = (detail.historical_consumption || []).map((h) => ({
    time: formatShortTime(h.recorded_at),
    interval_kwh: h.interval_kwh,
    power_w: h.power_w,
  }));

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2 text-xs font-medium text-[#059669]">
        <Link to="/theft-detection" className="inline-flex items-center gap-1 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Theft Detection
        </Link>
      </div>

      <PageHeader
        title={`${a.anomaly_type} — ${a.meter_code || ""}`}
        subtitle={`Detected ${formatDateTime(a.detected_at)} · Consumer: ${a.consumer_name || "Unassigned"} · Model: ${a.model_version} (${a.inference_mode})`}
        badge={
          <div className="flex items-center gap-2">
            <RiskBadge risk={a.risk_category} />
            <StatusBadge status={a.review_status} />
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <h2 className="mb-1 text-sm font-semibold text-[#17221D]">
            Historical Energy Consumption Timeline
          </h2>
          <p className="mb-4 text-xs text-[#5A6D63]">
            Context surrounding the detected deviation ({a.data_source})
          </p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
                <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#5A6D63" }} />
                <YAxis tick={{ fontSize: 11, fill: "#5A6D63" }} unit=" kWh" />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey="interval_kwh"
                  name="Interval Energy (kWh)"
                  stroke="#059669"
                  fill="#A7F3D0"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="space-y-4 p-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-[#059669]">
              Detection Reason
            </p>
            <p className="mt-1 text-sm text-[#17221D]">{a.detection_reason}</p>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-[#059669]">
              Recommended Investigation Action
            </p>
            <p className="mt-1 text-xs leading-relaxed text-[#4E6158]">{a.recommended_action}</p>
          </div>
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            {a.disclaimer}
          </div>
          {trigger && (
            <div className="border-t border-[#E5EAE7] pt-3">
              <p className="mb-2 text-xs font-semibold text-[#17221D]">Trigger Sensor Snapshot</p>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="rounded bg-[#FAFCFB] p-2">
                  Voltage: <strong>{formatNumber(trigger.voltage, 1)} V</strong>
                </div>
                <div className="rounded bg-[#FAFCFB] p-2">
                  Current: <strong>{formatNumber(trigger.current_amp, 2)} A</strong>
                </div>
                <div className="rounded bg-[#FAFCFB] p-2">
                  Power: <strong>{formatNumber(trigger.power_w, 1)} W</strong>
                </div>
                <div className="rounded bg-[#FAFCFB] p-2">
                  Energy: <strong>{formatNumber(trigger.interval_kwh, 3)} kWh</strong>
                </div>
              </div>
            </div>
          )}
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#17221D]">
            Extracted ML Feature Vector Snapshot
          </h2>
          <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
            {Object.entries(a.feature_snapshot || {}).map(([k, v]) => (
              <div key={k} className="rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-2.5">
                <span className="block truncate text-[10px] text-[#5A6D63]">{k}</span>
                <span className="font-semibold text-[#17221D]">{String(v)}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold text-[#17221D]">
            Linked Field Inspections &amp; Notes
          </h2>
          {a.investigation_notes && (
            <div className="mb-3 rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-3 text-xs text-[#17221D]">
              <strong>Case Notes:</strong> {a.investigation_notes}
            </div>
          )}
          {detail.linked_inspections?.length > 0 ? (
            <div className="space-y-2">
              {detail.linked_inspections.map((insp) => (
                <div
                  key={insp.id}
                  className="flex items-center justify-between rounded-lg border border-[#E5EAE7] p-3 text-xs"
                >
                  <div>
                    <p className="font-semibold text-[#17221D]">{insp.case_code}</p>
                    <p className="text-[#5A6D63]">
                      Inspector: {insp.assigned_inspector_name} · {insp.inspection_date}
                    </p>
                  </div>
                  <StatusBadge status={insp.inspection_status} />
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[#5A6D63]">No inspection case linked yet.</p>
          )}
        </Card>
      </div>
    </div>
  );
}
