import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { Edit2, Eye, Plus, Search } from "lucide-react";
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
  StatusBadge,
  ToastBanner,
} from "../components/ui/Primitives";

const meterSchema = z.object({
  meter_code: z.string().min(3, "Meter code required"),
  consumer_id: z.string().optional(),
  feeder_id: z.string().optional(),
  meter_type: z.enum(["consumer", "feeder"]),
  status: z.enum(["Online", "Offline", "Warning", "Maintenance"]),
  firmware_version: z.string().min(1),
  location_label: z.string().optional(),
});

export default function SmartMetersPage() {
  const { operatingMode } = useMode();
  const { canEditOperations } = useAuth();

  const [meters, setMeters] = useState([]);
  const [consumers, setConsumers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(meterSchema),
    defaultValues: {
      meter_code: "",
      consumer_id: "",
      feeder_id: "",
      meter_type: "consumer",
      status: "Offline",
      firmware_version: "PZEM-v2.1",
      location_label: "",
    },
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [mRes, cRes] = await Promise.all([
        api.get("/meters", {
          params: {
            mode: operatingMode,
            search: search.trim() || undefined,
            status: statusFilter || undefined,
          },
        }),
        api.get("/consumers", { params: { mode: operatingMode, limit: 200 } }),
      ]);
      setMeters(mRes.data.items || []);
      setConsumers(cRes.data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load smart meters."));
    } finally {
      setLoading(false);
    }
  }, [operatingMode, search, statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const openCreate = () => {
    setEditing(null);
    reset({
      meter_code: operatingMode === "simulation" ? `SIM-MTR-${Date.now().toString().slice(-3)}` : `MTR-${Date.now().toString().slice(-3)}`,
      consumer_id: "",
      feeder_id: "",
      meter_type: "consumer",
      status: "Offline",
      firmware_version: "PZEM-v2.1",
      location_label: "",
    });
    setModalOpen(true);
  };

  const openEdit = (m) => {
    setEditing(m);
    reset({
      meter_code: m.meter_code,
      consumer_id: m.consumer_id || "",
      feeder_id: m.feeder_id || "",
      meter_type: m.meter_type,
      status: m.status,
      firmware_version: m.firmware_version,
      location_label: m.location_label || "",
    });
    setModalOpen(true);
  };

  const onSubmit = async (values) => {
    const payload = {
      ...values,
      consumer_id: values.consumer_id || null,
      feeder_id: values.feeder_id || null,
    };
    try {
      if (editing) {
        const { meter_code, ...patch } = payload;
        await api.patch(`/meters/${editing.id}`, patch);
        setNotice({ type: "success", message: `Meter ${editing.meter_code} updated.` });
      } else {
        await api.post("/meters", {
          ...payload,
          record_source: operatingMode === "simulation" ? "simulation" : "production",
        });
        setNotice({ type: "success", message: `Meter ${values.meter_code} registered.` });
      }
      setModalOpen(false);
      await loadData();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  const feederMeters = meters.filter((m) => m.meter_type === "feeder");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Smart Meter Fleet"
        subtitle="Register meters, bind consumers & upstream feeders, and track communication failures."
        badge={<DataSourceBadge mode={operatingMode} />}
        actions={
          canEditOperations && (
            <button
              type="button"
              onClick={openCreate}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#047857]"
            >
              <Plus className="h-4 w-4" /> Register Meter
            </button>
          )
        }
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A6D63]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search meter code or location..."
              className="w-full rounded-lg border border-[#E5EAE7] py-2 pl-9 pr-3 text-sm focus:border-[#059669] focus:outline-none"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm"
          >
            <option value="">All Meter Statuses</option>
            <option value="Online">Online</option>
            <option value="Offline">Offline</option>
            <option value="Warning">Warning</option>
            <option value="Maintenance">Maintenance</option>
          </select>
        </div>
      </Card>

      {loading && meters.length === 0 ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={loadData} />
      ) : meters.length === 0 ? (
        <EmptyState
          title="No smart meters registered in this mode"
          description="Register a smart meter here to link consumers and ESP32 hardware sensors."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E5EAE7] bg-[#FAFCFB] text-xs font-semibold uppercase tracking-wider text-[#5A6D63]">
                <tr>
                  <th className="px-4 py-3">Meter ID</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Assigned Consumer</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Comm Failures</th>
                  <th className="px-4 py-3">Missing Readings</th>
                  <th className="px-4 py-3">Last Seen</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5EAE7]">
                {meters.map((m) => (
                  <tr key={m.id} className="hover:bg-[#FAFCFB]">
                    <td className="px-4 py-3 font-semibold text-[#059669]">
                      <Link to={`/meters/${m.id}`} className="hover:underline">
                        {m.meter_code}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-xs capitalize text-[#4E6158]">{m.meter_type}</td>
                    <td className="px-4 py-3 text-xs">
                      {m.consumer_name ? (
                        <Link to={`/consumers/${m.consumer_id}`} className="font-medium text-[#17221D] hover:underline">
                          {m.consumer_name}
                        </Link>
                      ) : (
                        <span className="text-[#5A6D63]">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={m.status} />
                    </td>
                    <td className="px-4 py-3 text-xs">{m.communication_failures}</td>
                    <td className="px-4 py-3 text-xs">{m.missing_readings_count}</td>
                    <td className="px-4 py-3 text-xs text-[#5A6D63]">{formatDateTime(m.last_communication_at)}</td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Link
                          to={`/meters/${m.id}`}
                          className="rounded-lg border border-[#E5EAE7] p-1.5 text-[#4E6158] hover:bg-[#ECFDF5] hover:text-[#059669]"
                          title="Measurement history"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </Link>
                        {canEditOperations && (
                          <button
                            type="button"
                            onClick={() => openEdit(m)}
                            className="rounded-lg border border-[#E5EAE7] p-1.5 text-[#4E6158] hover:bg-[#ECFDF5] hover:text-[#059669]"
                            title="Edit meter"
                          >
                            <Edit2 className="h-3.5 w-3.5" />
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
        open={modalOpen}
        title={editing ? `Edit Meter ${editing.meter_code}` : "Register Smart Meter"}
        onClose={() => setModalOpen(false)}
      >
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-3.5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium">Meter ID</label>
              <input
                {...register("meter_code")}
                disabled={Boolean(editing)}
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm disabled:bg-slate-50"
              />
              {errors.meter_code && <p className="mt-1 text-xs text-red-600">{errors.meter_code.message}</p>}
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Meter Type</label>
              <select {...register("meter_type")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm">
                <option value="consumer">Consumer Meter</option>
                <option value="feeder">Upstream Feeder Meter</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium">Assign Consumer</label>
              <select {...register("consumer_id")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm">
                <option value="">Unassigned</option>
                {consumers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.consumer_code} — {c.full_name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Upstream Feeder (Optional)</label>
              <select {...register("feeder_id")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm">
                <option value="">None</option>
                {feederMeters.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.meter_code}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium">Status</label>
              <select {...register("status")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm">
                <option value="Online">Online</option>
                <option value="Offline">Offline</option>
                <option value="Warning">Warning</option>
                <option value="Maintenance">Maintenance</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Firmware Version</label>
              <input {...register("firmware_version")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm" />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium">Location Description</label>
            <input {...register("location_label")} placeholder="Substation / Pole / Address" className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm" />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-xs font-medium">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857]">
              {isSubmitting ? "Saving..." : editing ? "Update Meter" : "Register Meter"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
