import React, { useCallback, useEffect, useState } from "react";
import { Save, Shield, Sliders } from "lucide-react";
import { api } from "../lib/api";
import { extractErrorMessage, formatDateTime } from "../lib/formatters";
import { useAuth } from "../context/AuthContext";
import { useMode } from "../context/ModeContext";
import {
  Card,
  LoadingState,
  PageHeader,
  StatusBadge,
  ToastBanner,
} from "../components/ui/Primitives";

export default function SettingsPage() {
  const { user, canEditOperations, isAdmin } = useAuth();
  const { simSettings, updateSettings } = useMode();

  const [form, setForm] = useState(simSettings);
  const [users, setUsers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState(null);

  useEffect(() => {
    setForm(simSettings);
  }, [simSettings]);

  const loadAdminPanels = useCallback(async () => {
    setLoading(true);
    try {
      if (canEditOperations) {
        const uRes = await api.get("/settings/users");
        setUsers(uRes.data.items || []);
      }
      if (isAdmin) {
        const aRes = await api.get("/settings/audit-logs");
        setAuditLogs(aRes.data.items || []);
      }
    } catch {
      // non-admin roles stay clean
    } finally {
      setLoading(false);
    }
  }, [canEditOperations, isAdmin]);

  useEffect(() => {
    loadAdminPanels();
  }, [loadAdminPanels]);

  const handleSaveSim = async (e) => {
    e.preventDefault();
    try {
      await updateSettings({
        operating_mode: form.operating_mode,
        auto_generate: form.auto_generate,
        interval_seconds: Number(form.interval_seconds),
        anomaly_probability: Number(form.anomaly_probability),
        disconnect_probability: Number(form.disconnect_probability),
        feeder_loss_ratio: Number(form.feeder_loss_ratio),
        active_scenario: form.active_scenario,
      });
      setNotice({ type: "success", message: "Operating mode & simulation parameters saved." });
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  const handleRoleChange = async (userId, newRole) => {
    try {
      await api.patch(`/settings/users/${userId}`, { role: newRole });
      setNotice({ type: "success", message: "User role updated." });
      await loadAdminPanels();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  if (loading && isAdmin && users.length === 0) return <LoadingState />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="System & Security Settings"
        subtitle="Configure operating mode, simulation engine parameters, RBAC user roles, and security audit logs."
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      {/* Current User Card */}
      <Card className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-[#059669]">
              Signed-In Session
            </p>
            <p className="mt-1 text-base font-semibold text-[#17221D]">
              {user?.full_name} ({user?.email})
            </p>
            <p className="text-xs text-[#5A6D63]">
              Department: {user?.department} · Auth Provider: {user?.auth_provider}
            </p>
          </div>
          <StatusBadge status={user?.role} />
        </div>
      </Card>

      {/* Operating Mode & Simulation Parameters */}
      <Card className="p-5">
        <div className="mb-4 flex items-center gap-2">
          <Sliders className="h-4 w-4 text-[#059669]" />
          <h2 className="text-sm font-semibold text-[#17221D]">
            Operating Mode &amp; Simulation Engine Settings
          </h2>
        </div>
        <form onSubmit={handleSaveSim} className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium">Operating Mode</label>
            <select
              disabled={!canEditOperations}
              value={form.operating_mode}
              onChange={(e) => setForm({ ...form, operating_mode: e.target.value })}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm disabled:bg-slate-50"
            >
              <option value="simulation">SIMULATION MODE</option>
              <option value="iot">LIVE IOT MODE</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Simulation Scenario</label>
            <select
              disabled={!canEditOperations}
              value={form.active_scenario}
              onChange={(e) => setForm({ ...form, active_scenario: e.target.value })}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm disabled:bg-slate-50"
            >
              <option value="normal_mixed">Normal Mixed Load</option>
              <option value="night_spike">Overnight Load Surge</option>
              <option value="bypass_drop">Meter Bypass Drop Indicator</option>
              <option value="feeder_mismatch">Feeder vs Meter Discrepancy</option>
              <option value="comms_dropout">Communication Instability</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Tick Interval (seconds)</label>
            <input
              type="number"
              min={2}
              max={300}
              disabled={!canEditOperations}
              value={form.interval_seconds}
              onChange={(e) => setForm({ ...form, interval_seconds: e.target.value })}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm disabled:bg-slate-50"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Anomaly Probability (0..1)</label>
            <input
              type="number"
              step="0.01"
              min={0}
              max={1}
              disabled={!canEditOperations}
              value={form.anomaly_probability}
              onChange={(e) => setForm({ ...form, anomaly_probability: e.target.value })}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm disabled:bg-slate-50"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Disconnect Probability (0..1)</label>
            <input
              type="number"
              step="0.01"
              min={0}
              max={1}
              disabled={!canEditOperations}
              value={form.disconnect_probability}
              onChange={(e) => setForm({ ...form, disconnect_probability: e.target.value })}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm disabled:bg-slate-50"
            />
          </div>
          <div className="flex items-end gap-3">
            <label className="flex items-center gap-2 text-xs font-medium text-[#17221D]">
              <input
                type="checkbox"
                disabled={!canEditOperations}
                checked={Boolean(form.auto_generate)}
                onChange={(e) => setForm({ ...form, auto_generate: e.target.checked })}
                className="h-4 w-4 accent-[#059669]"
              />
              Auto-generate ticks
            </label>
            {canEditOperations && (
              <button
                type="submit"
                className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857]"
              >
                <Save className="h-3.5 w-3.5" /> Save Config
              </button>
            )}
          </div>
        </form>
      </Card>

      {/* Admin User Role Management */}
      {isAdmin && (
        <Card className="overflow-hidden">
          <div className="flex items-center gap-2 border-b border-[#E5EAE7] px-5 py-3.5">
            <Shield className="h-4 w-4 text-[#059669]" />
            <h2 className="text-sm font-semibold text-[#17221D]">Role-Based Access Control (Users)</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#E5EAE7] bg-[#FAFCFB] font-semibold uppercase tracking-wider text-[#5A6D63]">
                <tr>
                  <th className="px-4 py-3">User</th>
                  <th className="px-4 py-3">Email</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5EAE7]">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="px-4 py-3 font-semibold text-[#17221D]">{u.full_name}</td>
                    <td className="px-4 py-3 text-[#4E6158]">{u.email}</td>
                    <td className="px-4 py-3 text-[#4E6158]">{u.department}</td>
                    <td className="px-4 py-3">
                      <select
                        value={u.role}
                        onChange={(e) => handleRoleChange(u.id, e.target.value)}
                        className="rounded border border-[#E5EAE7] bg-white px-2 py-1 text-xs"
                      >
                        <option value="Admin">Admin</option>
                        <option value="Operator">Operator</option>
                        <option value="Inspector">Inspector</option>
                        <option value="Viewer">Viewer</option>
                      </select>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={u.is_active ? "Active" : "Deactivated"} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Admin Audit Logs */}
      {isAdmin && (
        <Card className="overflow-hidden">
          <div className="border-b border-[#E5EAE7] px-5 py-3.5">
            <h2 className="text-sm font-semibold text-[#17221D]">Security &amp; Operations Audit Trail</h2>
          </div>
          <div className="max-h-72 overflow-y-auto divide-y divide-[#E5EAE7]">
            {auditLogs.map((l) => (
              <div key={l.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-2.5 text-xs">
                <div>
                  <span className="font-semibold text-[#059669]">{l.action}</span>{" "}
                  <span className="text-[#17221D]">({l.entity_type} {l.entity_id})</span>{" "}
                  <span className="text-[#5A6D63]">by {l.actor_email} [{l.actor_role}]</span>
                </div>
                <span className="text-[#5A6D63]">{formatDateTime(l.created_at)}</span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
