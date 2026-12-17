import React, { useCallback, useEffect, useState } from "react";
import { Check, ClipboardPlus, Eye, Search } from "lucide-react";
import { api } from "../lib/api";
import { extractErrorMessage, formatDateTime } from "../lib/formatters";
import { useAuth } from "../context/AuthContext";
import { useMode } from "../context/ModeContext";
import {
  Card,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  LoadingState,
  Modal,
  PageHeader,
  RiskBadge,
  StatusBadge,
  ToastBanner,
} from "../components/ui/Primitives";

export default function AlertsCenterPage() {
  const { operatingMode } = useMode();
  const { canEditOperations, canInvestigate } = useAuth();

  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);

  const [priority, setPriority] = useState("");
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [selectedAlert, setSelectedAlert] = useState(null);

  const fetchAlerts = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get("/alerts", {
        params: {
          mode: operatingMode,
          priority: priority || undefined,
          category: category || undefined,
          search: search.trim() || undefined,
        },
      });
      setAlerts(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load alerts."));
    } finally {
      setLoading(false);
    }
  }, [operatingMode, priority, category, search]);

  useEffect(() => {
    fetchAlerts();
  }, [fetchAlerts]);

  const updateAlert = async (alertId, patch) => {
    try {
      await api.patch(`/alerts/${alertId}`, patch);
      setNotice({ type: "success", message: "Alert status updated." });
      await fetchAlerts();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  const linkToInspection = async (alertId) => {
    try {
      const { data } = await api.post(`/alerts/${alertId}/link-inspection`);
      setNotice({ type: "success", message: `${data.message} (${data.case_code})` });
      await fetchAlerts();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Alerts Center"
        subtitle="Operational & anomaly indicator notifications. Unverified anomalies never trigger confirmed theft alerts."
        badge={<DataSourceBadge mode={operatingMode} />}
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A6D63]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by meter ID..."
              className="w-full rounded-lg border border-[#E5EAE7] py-2 pl-9 pr-3 text-sm focus:border-[#059669] focus:outline-none"
            />
          </div>
          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm"
          >
            <option value="">All Priorities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm"
          >
            <option value="">All Alert Categories</option>
            <option value="Abnormal consumption">Abnormal consumption</option>
            <option value="Possible meter tampering indicator">Possible meter tampering indicator</option>
            <option value="Unexpected meter disconnection">Unexpected meter disconnection</option>
            <option value="Communication failure">Communication failure</option>
            <option value="High energy usage">High energy usage</option>
            <option value="Feeder and consumer energy mismatch">Feeder and consumer energy mismatch</option>
          </select>
        </div>
      </Card>

      {loading && alerts.length === 0 ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={fetchAlerts} />
      ) : alerts.length === 0 ? (
        <EmptyState title="No alerts in queue" description="No alerts match your filters in this mode." />
      ) : (
        <div className="space-y-3">
          {alerts.map((al) => (
            <Card
              key={al.id}
              className={`p-4 ${!al.is_read ? "border-l-4 border-l-[#059669]" : ""}`}
            >
              <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <RiskBadge risk={al.priority} />
                    <span className="text-xs font-semibold text-[#059669]">{al.meter_code}</span>
                    <span className="text-xs text-[#5A6D63]">· {al.category}</span>
                    <StatusBadge status={al.is_resolved ? "Resolved" : al.is_read ? "Read" : "Unread"} />
                  </div>
                  <h3 className="text-sm font-semibold text-[#17221D]">{al.title}</h3>
                  <p className="text-xs text-[#4E6158]">{al.message}</p>
                  <p className="text-[11px] text-[#5A6D63]">
                    {al.consumer_name ? `Consumer: ${al.consumer_name} · ` : ""}
                    {formatDateTime(al.created_at)}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedAlert(al)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#E5EAE7] bg-white px-2.5 py-1.5 text-xs font-medium hover:bg-[#ECFDF5]"
                  >
                    <Eye className="h-3.5 w-3.5" /> Details
                  </button>
                  {canInvestigate && !al.is_read && (
                    <button
                      type="button"
                      onClick={() => updateAlert(al.id, { is_read: true })}
                      className="rounded-lg border border-[#E5EAE7] bg-white px-2.5 py-1.5 text-xs font-medium hover:bg-[#ECFDF5]"
                    >
                      Mark Read
                    </button>
                  )}
                  {canInvestigate && !al.is_resolved && (
                    <button
                      type="button"
                      onClick={() => updateAlert(al.id, { is_resolved: true })}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#059669] px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-[#047857]"
                    >
                      <Check className="h-3.5 w-3.5" /> Resolve
                    </button>
                  )}
                  {canEditOperations && (
                    <button
                      type="button"
                      onClick={() => linkToInspection(al.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#059669] bg-[#ECFDF5] px-2.5 py-1.5 text-xs font-semibold text-[#047857] hover:bg-[#d1fae5]"
                    >
                      <ClipboardPlus className="h-3.5 w-3.5" /> Link Inspection
                    </button>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={Boolean(selectedAlert)} title="Alert Detail" onClose={() => setSelectedAlert(null)}>
        {selectedAlert && (
          <div className="space-y-3 text-xs">
            <div className="flex items-center gap-2">
              <RiskBadge risk={selectedAlert.priority} />
              <span className="font-semibold text-[#17221D]">{selectedAlert.category}</span>
            </div>
            <p className="text-sm font-semibold text-[#17221D]">{selectedAlert.title}</p>
            <p className="leading-relaxed text-[#4E6158]">{selectedAlert.message}</p>
            <div className="rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-3 space-y-1">
              <p><strong>Meter:</strong> {selectedAlert.meter_code}</p>
              <p><strong>Consumer:</strong> {selectedAlert.consumer_name || "Unassigned"}</p>
              <p><strong>Data Source:</strong> {selectedAlert.data_source}</p>
              <p><strong>Created:</strong> {formatDateTime(selectedAlert.created_at)}</p>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
