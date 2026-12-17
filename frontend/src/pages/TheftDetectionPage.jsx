import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Brain, Eye, RefreshCw, Search, ShieldAlert, Wrench } from "lucide-react";
import { api } from "../lib/api";
import { extractErrorMessage, formatDateTime, formatNumber } from "../lib/formatters";
import { useAuth } from "../context/AuthContext";
import { useMode } from "../context/ModeContext";
import {
  Card,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  Modal,
  PageHeader,
  RiskBadge,
  StatusBadge,
  ToastBanner,
} from "../components/ui/Primitives";

export default function TheftDetectionPage() {
  const { operatingMode } = useMode();
  const { canEditOperations, canInvestigate } = useAuth();

  const [data, setData] = useState(null);
  const [mlStatus, setMlStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);

  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [trainingBusy, setTrainingBusy] = useState(false);

  // Action modal state
  const [activeCase, setActiveCase] = useState(null);
  const [reviewStatus, setReviewStatus] = useState("Under Review");
  const [inspectorName, setInspectorName] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [anomRes, mlRes] = await Promise.all([
        api.get("/anomalies", {
          params: {
            mode: operatingMode,
            risk_category: riskFilter || undefined,
            review_status: statusFilter || undefined,
            search: search.trim() || undefined,
          },
        }),
        api.get("/anomalies/ml/status"),
      ]);
      setData(anomRes.data);
      setMlStatus(mlRes.data);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load anomaly cases."));
    } finally {
      setLoading(false);
    }
  }, [operatingMode, riskFilter, statusFilter, search]);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  const handleTrainModel = async () => {
    setTrainingBusy(true);
    try {
      const { data: res } = await api.post("/anomalies/ml/train", {
        mode: operatingMode,
        contamination: 0.08,
        include_random_forest: true,
      });
      setNotice({
        type: "success",
        message: `Isolation Forest trained (${res.metadata.model_version}) on ${res.metadata.training_samples} samples.`,
      });
      await fetchAll();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    } finally {
      setTrainingBusy(false);
    }
  };

  const openActionModal = (item) => {
    setActiveCase(item);
    setReviewStatus(item.review_status);
    setInspectorName("");
    setNotes(item.investigation_notes || "");
  };

  const submitCaseUpdate = async (e) => {
    e.preventDefault();
    if (!activeCase) return;
    setSaving(true);
    try {
      await api.patch(`/anomalies/${activeCase.id}`, {
        review_status: reviewStatus,
        investigation_notes: notes,
        assigned_inspector_name: inspectorName.trim() || undefined,
      });
      setNotice({ type: "success", message: "Anomaly investigation case updated." });
      setActiveCase(null);
      await fetchAll();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    } finally {
      setSaving(false);
    }
  };

  const summary = data?.summary || {};
  const items = data?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Theft & Anomaly Detection"
        subtitle="Isolation Forest + statistical baseline usage deviations for field verification."
        badge={<DataSourceBadge mode={operatingMode} />}
        actions={
          canEditOperations && (
            <button
              type="button"
              disabled={trainingBusy}
              onClick={handleTrainModel}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#047857] disabled:opacity-60"
            >
              <Brain className="h-4 w-4" />
              {trainingBusy ? "Training Model..." : "Retrain Isolation Forest"}
            </button>
          )
        }
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      {/* Advisory + ML Model Version Banner */}
      <Card className="border-[#A7F3D0] bg-[#ECFDF5]/60 p-4">
        <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
          <div className="flex items-start gap-2.5">
            <ShieldAlert className="mt-0.5 h-5 w-5 text-[#059669]" />
            <div>
              <p className="text-xs font-semibold text-[#17221D]">
                Investigation Indicator Policy (No Automatic Theft Accusation)
              </p>
              <p className="text-xs text-[#4E6158]">
                Anomaly scores reflect statistical/ML pattern deviations (0.00–1.00), NOT theft probabilities. Physical field inspection is required before confirming unauthorized usage.
              </p>
            </div>
          </div>
          {mlStatus && (
            <div className="shrink-0 rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-xs">
              <p className="font-semibold text-[#17221D]">
                Model: {mlStatus.model_version}
              </p>
              <p className="text-[11px] text-[#5A6D63]">
                {mlStatus.is_ml_trained
                  ? `${mlStatus.active_inference_mode} (${mlStatus.training_samples} samples)`
                  : `Statistical Baseline (need >= ${mlStatus.min_required_samples} samples)`}
              </p>
            </div>
          )}
        </div>
      </Card>

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard title="Total Detected" value={summary.total_detected ?? 0} />
        <KpiCard title="High / Critical Risk" value={summary.high_risk ?? 0} tone="danger" />
        <KpiCard title="Medium Risk" value={summary.medium_risk ?? 0} tone="warning" />
        <KpiCard title="Pending Investigation" value={summary.pending ?? 0} tone="warning" />
        <KpiCard title="Resolved Cases" value={summary.resolved ?? 0} />
      </div>

      {/* Filters */}
      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A6D63]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search meter ID, consumer, or anomaly type..."
              className="w-full rounded-lg border border-[#E5EAE7] py-2 pl-9 pr-3 text-sm focus:border-[#059669] focus:outline-none"
            />
          </div>
          <select
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm focus:border-[#059669] focus:outline-none"
          >
            <option value="">All Risk Levels</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm focus:border-[#059669] focus:outline-none"
          >
            <option value="">All Review Statuses</option>
            <option value="Pending">Pending</option>
            <option value="Under Review">Under Review</option>
            <option value="Assigned">Assigned</option>
            <option value="Resolved">Resolved</option>
            <option value="Dismissed">Dismissed</option>
          </select>
        </div>
      </Card>

      {loading && !data ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={fetchAll} />
      ) : items.length === 0 ? (
        <EmptyState
          title="No anomaly indicators found"
          description="No usage deviations match the current filters in this operating mode."
          action={
            <button
              type="button"
              onClick={fetchAll}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5EAE7] bg-white px-3 py-1.5 text-xs font-medium"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E5EAE7] bg-[#FAFCFB] text-xs font-semibold uppercase tracking-wider text-[#5A6D63]">
                <tr>
                  <th className="px-4 py-3">Meter ID</th>
                  <th className="px-4 py-3">Consumer</th>
                  <th className="px-4 py-3">Anomaly Type</th>
                  <th className="px-4 py-3">Risk Level</th>
                  <th className="px-4 py-3">Anomaly Score</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5EAE7]">
                {items.map((item) => (
                  <tr key={item.id} className="hover:bg-[#FAFCFB]">
                    <td className="px-4 py-3 font-semibold text-[#059669]">
                      <Link to={`/meters/${item.meter_id}`} className="hover:underline">
                        {item.meter_code || "—"}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-medium text-[#17221D]">{item.consumer_name || "Unassigned"}</div>
                      <div className="text-[#5A6D63]">{item.consumer_code || ""}</div>
                    </td>
                    <td className="px-4 py-3 text-xs font-medium text-[#17221D]">
                      {item.anomaly_type}
                    </td>
                    <td className="px-4 py-3">
                      <RiskBadge risk={item.risk_category} />
                    </td>
                    <td className="px-4 py-3 text-xs font-semibold text-[#17221D]">
                      {formatNumber(item.anomaly_score, 3)}
                    </td>
                    <td className="px-4 py-3 text-xs text-[#5A6D63]">
                      {formatDateTime(item.detected_at)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={item.review_status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Link
                          to={`/theft-detection/${item.id}`}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#E5EAE7] bg-white px-2.5 py-1 text-xs font-medium text-[#17221D] hover:bg-[#ECFDF5]"
                        >
                          <Eye className="h-3.5 w-3.5" /> Details
                        </Link>
                        {canInvestigate && (
                          <button
                            type="button"
                            onClick={() => openActionModal(item)}
                            className="inline-flex items-center gap-1 rounded-lg bg-[#059669] px-2.5 py-1 text-xs font-medium text-white hover:bg-[#047857]"
                          >
                            <Wrench className="h-3.5 w-3.5" /> Review
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal
        open={Boolean(activeCase)}
        title={`Review Anomaly Indicator · ${activeCase?.meter_code || ""}`}
        onClose={() => setActiveCase(null)}
      >
        <form onSubmit={submitCaseUpdate} className="space-y-4">
          <div className="rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-3 text-xs text-[#4E6158]">
            <p className="font-semibold text-[#17221D]">{activeCase?.anomaly_type}</p>
            <p className="mt-1">{activeCase?.detection_reason}</p>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#17221D]">Review Status</label>
            <select
              value={reviewStatus}
              onChange={(e) => setReviewStatus(e.target.value)}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            >
              <option value="Pending">Pending</option>
              <option value="Under Review">Under Review</option>
              <option value="Assigned">Assigned</option>
              <option value="Resolved">Resolved</option>
              <option value="Dismissed">Dismissed</option>
            </select>
          </div>
          {canEditOperations && (
            <div>
              <label className="mb-1 block text-xs font-medium text-[#17221D]">
                Assign Inspector (creates/updates inspection case)
              </label>
              <input
                type="text"
                value={inspectorName}
                onChange={(e) => setInspectorName(e.target.value)}
                placeholder="e.g. Kavita Rao (Field Inspector)"
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
              />
            </div>
          )}
          <div>
            <label className="mb-1 block text-xs font-medium text-[#17221D]">Investigation Notes</label>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Document field observation, meter seal status, or load check..."
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setActiveCase(null)}
              className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-xs font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857] disabled:opacity-60"
            >
              {saving ? "Saving..." : "Save Investigation Update"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
