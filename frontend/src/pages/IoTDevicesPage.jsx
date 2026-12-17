import React, { useCallback, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { Copy, Cpu, KeyRound, Plus, ShieldOff, Terminal } from "lucide-react";
import { api, API_BASE_URL } from "../lib/api";
import { extractErrorMessage, formatDateTime } from "../lib/formatters";
import { useAuth } from "../context/AuthContext";
import {
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  Modal,
  PageHeader,
  StatusBadge,
  ToastBanner,
} from "../components/ui/Primitives";

const deviceSchema = z.object({
  device_id: z.string().min(3, "Device ID required (letters, numbers, _, -)").regex(/^[A-Za-z0-9_-]+$/),
  meter_id: z.string().min(1, "Select a production smart meter"),
  device_name: z.string().min(2, "Device name required"),
  hardware_model: z.string().min(2),
  firmware_version: z.string().min(1),
});

export default function IoTDevicesPage() {
  const { canEditOperations } = useAuth();
  const [devices, setDevices] = useState([]);
  const [prodMeters, setProdMeters] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);

  const [registerOpen, setRegisterOpen] = useState(false);
  const [issuedCreds, setIssuedCreds] = useState(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(deviceSchema),
    defaultValues: {
      device_id: "ESP32_001",
      meter_id: "",
      device_name: "Feeder Node A",
      hardware_model: "ESP32-WROOM + PZEM-004T",
      firmware_version: "1.0.0",
    },
  });

  const loadDevices = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [dRes, mRes] = await Promise.all([
        api.get("/iot/devices"),
        api.get("/meters", { params: { mode: "iot", limit: 200 } }),
      ]);
      setDevices(dRes.data.items || []);
      setProdMeters(mRes.data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to load IoT devices."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDevices();
  }, [loadDevices]);

  const openRegister = () => {
    reset({
      device_id: `ESP32_${String(devices.length + 1).padStart(3, "0")}`,
      meter_id: prodMeters[0]?.id || "",
      device_name: "PZEM-004T Sensor Node",
      hardware_model: "ESP32-WROOM + PZEM-004T",
      firmware_version: "1.0.0",
    });
    setRegisterOpen(true);
  };

  const onSubmit = async (values) => {
    try {
      const { data } = await api.post("/iot/devices", values);
      setRegisterOpen(false);
      setIssuedCreds(data);
      setNotice({ type: "success", message: `Device ${data.device.device_id} registered.` });
      await loadDevices();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  const handleRevoke = async (dev) => {
    try {
      await api.post(`/iot/devices/${dev.id}/revoke`);
      setNotice({ type: "success", message: `Revoked credentials for ${dev.device_id}.` });
      await loadDevices();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="ESP32 & IoT Device Management"
        subtitle="Register hardware nodes, bind authorized smart meters, monitor API connectivity, and revoke keys."
        actions={
          canEditOperations && (
            <button
              type="button"
              onClick={openRegister}
              disabled={prodMeters.length === 0}
              title={prodMeters.length === 0 ? "First register a meter in Live IoT Mode" : "Register ESP32 Device"}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#047857] disabled:opacity-50"
            >
              <Plus className="h-4 w-4" /> Register ESP32 Device
            </button>
          )
        }
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      {/* Ingestion Architecture & Security Banner */}
      <Card className="border-[#E5EAE7] bg-white p-5">
        <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
          <div className="flex items-start gap-3">
            <div className="rounded-lg bg-[#ECFDF5] p-2.5 text-[#059669]">
              <Terminal className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-[#17221D]">
                Authenticated Hardware Ingestion Endpoint
              </h2>
              <p className="mt-1 text-xs text-[#4E6158]">
                ESP32 + PZEM-004T devices POST JSON telemetry to{" "}
                <code className="rounded bg-[#FAFCFB] px-1.5 py-0.5 font-mono text-[#047857]">
                  POST {API_BASE_URL}/iot/readings
                </code>{" "}
                with headers <code className="font-mono">X-Device-ID</code> and{" "}
                <code className="font-mono">X-Device-Key</code>. Unregistered or meter-mismatched requests are rejected and logged.
              </p>
            </div>
          </div>
          {prodMeters.length === 0 && (
            <span className="shrink-0 rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-800">
              Switch to LIVE IOT MODE on Smart Meters to register a production meter first.
            </span>
          )}
        </div>
      </Card>

      {issuedCreds && (
        <Card className="border-[#059669] bg-[#ECFDF5] p-5">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-[#047857]">
                <KeyRound className="h-4 w-4" />
                One-Time Device API Key Issued for {issuedCreds.device.device_id}
              </div>
              <p className="text-xs text-[#17221D]">{issuedCreds.warning}</p>
              <div className="flex flex-wrap items-center gap-2">
                <code className="rounded-lg border border-[#A7F3D0] bg-white px-3 py-1.5 font-mono text-xs text-[#17221D]">
                  {issuedCreds.api_key}
                </code>
                <button
                  type="button"
                  onClick={() => navigator.clipboard?.writeText(issuedCreds.api_key)}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#A7F3D0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#047857] hover:bg-emerald-50"
                >
                  <Copy className="h-3.5 w-3.5" /> Copy Key
                </button>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setIssuedCreds(null)}
              className="text-xs font-medium text-[#4E6158] hover:underline"
            >
              Dismiss
            </button>
          </div>
        </Card>
      )}

      {loading && devices.length === 0 ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={loadDevices} />
      ) : devices.length === 0 ? (
        <EmptyState
          title="No ESP32 Hardware Devices Registered"
          description="GRIDGUARD AI never fakes hardware connectivity. Register a production meter in Live IoT Mode, then bind an ESP32 + PZEM-004T device here."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E5EAE7] bg-[#FAFCFB] text-xs font-semibold uppercase tracking-wider text-[#5A6D63]">
                <tr>
                  <th className="px-4 py-3">Device ID</th>
                  <th className="px-4 py-3">Bound Meter</th>
                  <th className="px-4 py-3">Hardware / Firmware</th>
                  <th className="px-4 py-3">Key Prefix</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Last Communication</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5EAE7]">
                {devices.map((d) => (
                  <tr key={d.id} className="hover:bg-[#FAFCFB]">
                    <td className="px-4 py-3 text-xs">
                      <div className="flex items-center gap-1.5 font-semibold text-[#17221D]">
                        <Cpu className="h-3.5 w-3.5 text-[#059669]" />
                        {d.device_id}
                      </div>
                      <div className="text-[#5A6D63]">{d.device_name}</div>
                    </td>
                    <td className="px-4 py-3 text-xs font-semibold text-[#059669]">{d.meter_code || "Unbound"}</td>
                    <td className="px-4 py-3 text-xs">
                      <div>{d.hardware_model}</div>
                      <div className="text-[#5A6D63]">FW v{d.firmware_version}</div>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-[#4E6158]">{d.api_key_prefix}…</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={d.status} />
                    </td>
                    <td className="px-4 py-3 text-xs text-[#5A6D63]">
                      {formatDateTime(d.last_communication_at)}
                      {d.last_ip ? ` (${d.last_ip})` : ""}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {canEditOperations && d.status !== "revoked" && (
                        <button
                          type="button"
                          onClick={() => handleRevoke(d)}
                          className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-white px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
                        >
                          <ShieldOff className="h-3.5 w-3.5" /> Revoke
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

      <Modal open={registerOpen} title="Register ESP32 + PZEM-004T Device" onClose={() => setRegisterOpen(false)}>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-3.5">
          <div>
            <label className="mb-1 block text-xs font-medium">Device Identifier</label>
            <input {...register("device_id")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm" />
            {errors.device_id && <p className="mt-1 text-xs text-red-600">{errors.device_id.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Authorized Production Meter</label>
            <select {...register("meter_id")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm">
              {prodMeters.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.meter_code} {m.consumer_name ? `— ${m.consumer_name}` : ""}
                </option>
              ))}
            </select>
            {errors.meter_id && <p className="mt-1 text-xs text-red-600">{errors.meter_id.message}</p>}
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Device Friendly Name</label>
            <input {...register("device_name")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium">Hardware Model</label>
              <input {...register("hardware_model")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Firmware</label>
              <input {...register("firmware_version")} className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setRegisterOpen(false)} className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-xs font-medium">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857]">
              {isSubmitting ? "Registering..." : "Issue Device Key"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
