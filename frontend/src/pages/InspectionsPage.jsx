import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ClipboardCheck, Plus } from "lucide-react";
import { api } from "../lib/api";
import { extractErrorMessage } from "../lib/formatters";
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
  StatusBadge,
  ToastBanner,
} from "../components/ui/Primitives";

export default function InspectionsPage() {
  const { operatingMode } = useMode();
  const { canEditOperations, canInvestigate, isAdmin } = useAuth();

  const [inspections, setInspections] = useState([]);
  const [meters, setMeters] = useState([]);
  const [inspectors, setInspectors] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [newMeterId, setNewMeterId] = useState("");
  const [newInspectorId, setNewInspectorId] = useState("");
  const [newNotes, setNewNotes] = useState("");

  const [activeCase, setActiveCase] = useState(null);
  const [editStatus, setEditStatus] = useState("Under Investigation");
  const [editNotes, setEditNotes] = useState("");
  const [editFindings, setEditFindings] = useState("");
  const [editEvidence, setEditEvidence] = useState("");
  const [editInspectorId, setEditInspectorId] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const reqs = [
        api.get("/inspections", {
          params: { mode: operatingMode, inspection_status: statusFilter || undefined },
        }),
        api.get("/meters", { params: { mode: operatingMode } }),
      ];
      if (canEditOperations) {
        reqs.push(api.get("/settings/users"));
      }
      const [iRes, mRes, uRes] = await Promise.all(reqs);
      setInspections(iRes.data.items || []);
      setMeters(mRes.data.items || []);
      if (uRes) {
        setInspectors((uRes.data.items || []).filter((u) => u.role === "Inspector" || u.role === "Operator"));
      }
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to load inspection cases."));
    } finally {
      setLoading(false);
    }
  }, [operatingMode, statusFilter, canEditOperations]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreate = async (e) => {
    e.preventDefault();
    const inspObj = inspectors.find((u) => u.id === newInspectorId);
    try {
      await api.post("/inspections", {
        meter_id: newMeterId,
        assigned_inspector_id: newInspectorId || null,
        assigned_inspector_name: inspObj ? inspObj.full_name : "",
        investigation_notes: newNotes,
        data_source: operatingMode,
      });
      setNotice({ type: "success", message: "Field inspection case created." });
      setCreateOpen(false);
      setNewNotes("");
      await loadData();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  const openUpdate = (item) => {
    setActiveCase(item);
    setEditStatus(item.inspection_status);
    setEditNotes(item.investigation_notes || "");
    setEditFindings(item.final_findings || "");
    setEditEvidence((item.evidence_references || []).map((e) => e.reference || e).join(", "));
    setEditInspectorId(item.assigned_inspector_id || "");
  };

  const handleUpdate = async (e, approveReview = false) => {
    e.preventDefault();
    if (!activeCase) return;
    const inspObj = inspectors.find((u) => u.id === editInspectorId);
    const evidenceList = editEvidence
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((ref) => ({ reference: ref }));

    try {
      await api.patch(`/inspections/${activeCase.id}`, {
        inspection_status: editStatus,
        investigation_notes: editNotes,
        final_findings: editFindings,
        evidence_references: evidenceList,
        ...(canEditOperations && editInspectorId
          ? {
              assigned_inspector_id: editInspectorId,
              assigned_inspector_name: inspObj ? inspObj.full_name : activeCase.assigned_inspector_name,
            }
          : {}),
        approve_review: approveReview || undefined,
      });
      setNotice({
        type: "success",
        message: approveReview ? "Inspection case findings approved by Admin." : "Inspection case updated.",
      });
      setActiveCase(null);
      await loadData();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Field Inspection Workflow"
        subtitle="Assign field teams, document physical meter checks, submit findings, and complete admin review."
        badge={<DataSourceBadge mode={operatingMode} />}
        actions={
          canEditOperations && (
            <button
              type="button"
              onClick={() => {
                setNewMeterId(meters[0]?.id || "");
                setCreateOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#047857]"
            >
              <Plus className="h-4 w-4" /> New Inspection Case
            </button>
          )
        }
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      <Card className="p-4">
        <div className="flex flex-wrap items-center gap-2">
          {["", "Pending", "Assigned", "Under Investigation", "Resolved", "Inconclusive"].map((st) => (
            <button
              key={st || "all"}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                statusFilter === st
                  ? "bg-[#059669] text-white"
                  : "border border-[#E5EAE7] bg-white text-[#4E6158] hover:bg-[#ECFDF5]"
              }`}
            >
              {st || "All Cases"}
            </button>
          ))}
        </div>
      </Card>

      {loading && inspections.length === 0 ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={loadData} />
      ) : inspections.length === 0 ? (
        <EmptyState
          title="No inspection cases found"
          description="Create an inspection case or escalate an anomaly indicator from Theft Detection or Alerts Center."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E5EAE7] bg-[#FAFCFB] text-xs font-semibold uppercase tracking-wider text-[#5A6D63]">
                <tr>
                  <th className="px-4 py-3">Case ID</th>
                  <th className="px-4 py-3">Meter / Consumer</th>
                  <th className="px-4 py-3">Assigned Inspector</th>
                  <th className="px-4 py-3">Inspection Date</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Findings</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5EAE7]">
                {inspections.map((i) => (
                  <tr key={i.id} className="hover:bg-[#FAFCFB]">
                    <td className="px-4 py-3 font-semibold text-[#059669]">{i.case_code}</td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-semibold text-[#17221D]">{i.meter_code}</div>
                      <div className="text-[#5A6D63]">{i.consumer_name || "Unassigned"}</div>
                    </td>
                    <td className="px-4 py-3 text-xs">{i.assigned_inspector_name || "Unassigned"}</td>
                    <td className="px-4 py-3 text-xs text-[#5A6D63]">{i.inspection_date}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={i.inspection_status} />
                    </td>
                    <td className="max-w-xs truncate px-4 py-3 text-xs text-[#4E6158]">
                      {i.final_findings || i.investigation_notes || "—"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {canInvestigate && (
                        <button
                          type="button"
                          onClick={() => openUpdate(i)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#059669] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#047857]"
                        >
                          <ClipboardCheck className="h-3.5 w-3.5" /> Manage
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Create Case Modal */}
      <Modal open={createOpen} title="Create Field Inspection Case" onClose={() => setCreateOpen(false)}>
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium">Target Meter</label>
            <select
              value={newMeterId}
              onChange={(e) => setNewMeterId(e.target.value)}
              required
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            >
              {meters.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.meter_code} {m.consumer_name ? `— ${m.consumer_name}` : ""}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Assign Inspector</label>
            <select
              value={newInspectorId}
              onChange={(e) => setNewInspectorId(e.target.value)}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            >
              <option value="">Pending Assignment</option>
              {inspectors.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} ({u.role})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Initial Notes</label>
            <textarea
              rows={3}
              value={newNotes}
              onChange={(e) => setNewNotes(e.target.value)}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCreateOpen(false)} className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-xs font-medium">
              Cancel
            </button>
            <button type="submit" className="rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857]">
              Create Case
            </button>
          </div>
        </form>
      </Modal>

      {/* Update Findings & Admin Review Modal */}
      <Modal
        open={Boolean(activeCase)}
        title={`Inspection Case · ${activeCase?.case_code || ""}`}
        onClose={() => setActiveCase(null)}
      >
        <form onSubmit={(e) => handleUpdate(e, false)} className="space-y-3.5">
          {canEditOperations && (
            <div>
              <label className="mb-1 block text-xs font-medium">Assigned Inspector</label>
              <select
                value={editInspectorId}
                onChange={(e) => setEditInspectorId(e.target.value)}
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
              >
                <option value="">Unassigned</option>
                {inspectors.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label className="mb-1 block text-xs font-medium">Inspection Status</label>
            <select
              value={editStatus}
              onChange={(e) => setEditStatus(e.target.value)}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            >
              <option value="Pending">Pending</option>
              <option value="Assigned">Assigned</option>
              <option value="Under Investigation">Under Investigation</option>
              <option value="Resolved">Resolved</option>
              <option value="Inconclusive">Inconclusive</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Investigation Notes</label>
            <textarea
              rows={2}
              value={editNotes}
              onChange={(e) => setEditNotes(e.target.value)}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Final Field Findings</label>
            <textarea
              rows={3}
              value={editFindings}
              onChange={(e) => setEditFindings(e.target.value)}
              placeholder="Physical meter seal verification, CT clamp measurement, or fault confirmation..."
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Supporting Evidence References (comma-separated IDs/URLs)</label>
            <input
              type="text"
              value={editEvidence}
              onChange={(e) => setEditEvidence(e.target.value)}
              placeholder="PHOTO-2026-01, SEAL-LOG-88"
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            />
          </div>
          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <button type="button" onClick={() => setActiveCase(null)} className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-xs font-medium">
              Cancel
            </button>
            <button type="submit" className="rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857]">
              Submit Findings
            </button>
            {isAdmin && (
              <button
                type="button"
                onClick={(e) => handleUpdate(e, true)}
                className="inline-flex items-center gap-1 rounded-lg border border-[#059669] bg-[#ECFDF5] px-3 py-2 text-xs font-semibold text-[#047857] hover:bg-[#d1fae5]"
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Approve Admin Review
              </button>
            )}
          </div>
        </form>
      </Modal>
    </div>
  );
}
