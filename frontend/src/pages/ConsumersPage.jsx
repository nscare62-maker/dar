import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { Edit2, Eye, Plus, Search, Trash2 } from "lucide-react";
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

const consumerSchema = z.object({
  consumer_code: z.string().min(3, "Required (min 3 chars)"),
  full_name: z.string().min(2, "Full name required"),
  email: z.string().email("Valid email required"),
  address: z.string().min(4, "Address required"),
  contact_number: z.string().min(6, "Contact number required"),
  connection_type: z.enum(["Residential", "Commercial", "Industrial", "Agricultural", "Municipal"]),
  tariff_category: z.enum([
    "LT-1 Domestic",
    "LT-2 Commercial",
    "HT-1 Industrial",
    "LT-3 Agriculture",
    "Public Utility",
  ]),
  account_status: z.enum(["Active", "Suspended", "Deactivated", "Pending"]),
});

export default function ConsumersPage() {
  const { operatingMode } = useMode();
  const { canEditOperations, isAdmin } = useAuth();

  const [consumers, setConsumers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);

  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(consumerSchema),
    defaultValues: {
      consumer_code: "",
      full_name: "",
      email: "",
      address: "",
      contact_number: "",
      connection_type: "Residential",
      tariff_category: "LT-1 Domestic",
      account_status: "Active",
    },
  });

  const loadConsumers = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get("/consumers", {
        params: {
          mode: operatingMode,
          search: search.trim() || undefined,
          connection_type: typeFilter || undefined,
          account_status: statusFilter || undefined,
        },
      });
      setConsumers(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to load consumers."));
    } finally {
      setLoading(false);
    }
  }, [operatingMode, search, typeFilter, statusFilter]);

  useEffect(() => {
    loadConsumers();
  }, [loadConsumers]);

  const openCreate = () => {
    setEditing(null);
    reset({
      consumer_code: operatingMode === "simulation" ? `SIM-CON-${Date.now().toString().slice(-4)}` : `CON-${Date.now().toString().slice(-4)}`,
      full_name: "",
      email: "",
      address: "",
      contact_number: "",
      connection_type: "Residential",
      tariff_category: "LT-1 Domestic",
      account_status: "Active",
    });
    setModalOpen(true);
  };

  const openEdit = (c) => {
    setEditing(c);
    reset({
      consumer_code: c.consumer_code,
      full_name: c.full_name,
      email: c.email,
      address: c.address,
      contact_number: c.contact_number,
      connection_type: c.connection_type,
      tariff_category: c.tariff_category,
      account_status: c.account_status,
    });
    setModalOpen(true);
  };

  const onSubmit = async (values) => {
    try {
      if (editing) {
        const { consumer_code, ...patch } = values;
        await api.patch(`/consumers/${editing.id}`, patch);
        setNotice({ type: "success", message: `Consumer ${editing.consumer_code} updated.` });
      } else {
        await api.post("/consumers", {
          ...values,
          record_source: operatingMode === "simulation" ? "simulation" : "production",
        });
        setNotice({ type: "success", message: `Consumer ${values.consumer_code} registered.` });
      }
      setModalOpen(false);
      await loadConsumers();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  const handleDeactivate = async (c) => {
    try {
      await api.delete(`/consumers/${c.id}`);
      setNotice({ type: "success", message: `Consumer ${c.consumer_code} deactivated.` });
      await loadConsumers();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Consumer Management"
        subtitle="Manage utility accounts, tariff categories, meter bindings, and historical usage."
        badge={<DataSourceBadge mode={operatingMode} />}
        actions={
          canEditOperations && (
            <button
              type="button"
              onClick={openCreate}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#047857]"
            >
              <Plus className="h-4 w-4" /> Add Consumer
            </button>
          )
        }
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A6D63]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search consumer ID, name, email, or address..."
              className="w-full rounded-lg border border-[#E5EAE7] py-2 pl-9 pr-3 text-sm focus:border-[#059669] focus:outline-none"
            />
          </div>
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm"
          >
            <option value="">All Connection Types</option>
            <option value="Residential">Residential</option>
            <option value="Commercial">Commercial</option>
            <option value="Industrial">Industrial</option>
            <option value="Agricultural">Agricultural</option>
            <option value="Municipal">Municipal</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="Active">Active</option>
            <option value="Suspended">Suspended</option>
            <option value="Deactivated">Deactivated</option>
            <option value="Pending">Pending</option>
          </select>
        </div>
      </Card>

      {loading && consumers.length === 0 ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={loadConsumers} />
      ) : consumers.length === 0 ? (
        <EmptyState
          title="No consumers registered in this mode"
          description={
            operatingMode === "iot"
              ? "Add production utility consumers here and link them to registered smart meters and ESP32 devices."
              : "Add or filter simulation consumers."
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E5EAE7] bg-[#FAFCFB] text-xs font-semibold uppercase tracking-wider text-[#5A6D63]">
                <tr>
                  <th className="px-4 py-3">Consumer ID</th>
                  <th className="px-4 py-3">Name &amp; Contact</th>
                  <th className="px-4 py-3">Connection / Tariff</th>
                  <th className="px-4 py-3">Meter ID</th>
                  <th className="px-4 py-3">Registered</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5EAE7]">
                {consumers.map((c) => (
                  <tr key={c.id} className="hover:bg-[#FAFCFB]">
                    <td className="px-4 py-3 font-semibold text-[#059669]">
                      <Link to={`/consumers/${c.id}`} className="hover:underline">
                        {c.consumer_code}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-semibold text-[#17221D]">{c.full_name}</div>
                      <div className="text-[#5A6D63]">{c.email} · {c.contact_number}</div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-medium text-[#17221D]">{c.connection_type}</div>
                      <div className="text-[#5A6D63]">{c.tariff_category}</div>
                    </td>
                    <td className="px-4 py-3 text-xs font-medium">
                      {c.meter_id ? (
                        <Link to={`/meters/${c.meter_id}`} className="text-[#059669] hover:underline">
                          {c.meter_code}
                        </Link>
                      ) : (
                        <span className="text-[#5A6D63]">Unassigned</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-[#5A6D63]">{c.registration_date}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={c.account_status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Link
                          to={`/consumers/${c.id}`}
                          className="rounded-lg border border-[#E5EAE7] p-1.5 text-[#4E6158] hover:bg-[#ECFDF5] hover:text-[#059669]"
                          title="View details"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </Link>
                        {canEditOperations && (
                          <button
                            type="button"
                            onClick={() => openEdit(c)}
                            className="rounded-lg border border-[#E5EAE7] p-1.5 text-[#4E6158] hover:bg-[#ECFDF5] hover:text-[#059669]"
                            title="Edit consumer"
                          >
                            <Edit2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                        {isAdmin && c.account_status !== "Deactivated" && (
                          <button
                            type="button"
                            onClick={() => handleDeactivate(c)}
                            className="rounded-lg border border-[#E5EAE7] p-1.5 text-red-600 hover:bg-red-50"
                            title="Deactivate consumer"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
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
        title={editing ? `Edit Consumer ${editing.consumer_code}` : "Register Utility Consumer"}
        onClose={() => setModalOpen(false)}
      >
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-3.5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium">Consumer ID</label>
              <input
                {...register("consumer_code")}
                disabled={Boolean(editing)}
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm disabled:bg-slate-50"
              />
              {errors.consumer_code && <p className="mt-1 text-xs text-red-600">{errors.consumer_code.message}</p>}
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Full Name</label>
              <input
                {...register("full_name")}
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
              />
              {errors.full_name && <p className="mt-1 text-xs text-red-600">{errors.full_name.message}</p>}
            </div>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium">Email</label>
              <input
                type="email"
                {...register("email")}
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
              />
              {errors.email && <p className="mt-1 text-xs text-red-600">{errors.email.message}</p>}
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Contact Number</label>
              <input
                {...register("contact_number")}
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
              />
              {errors.contact_number && <p className="mt-1 text-xs text-red-600">{errors.contact_number.message}</p>}
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Service Address</label>
            <input
              {...register("address")}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            />
            {errors.address && <p className="mt-1 text-xs text-red-600">{errors.address.message}</p>}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium">Connection Type</label>
              <select {...register("connection_type")} className="w-full rounded-lg border border-[#E5EAE7] px-2.5 py-2 text-sm">
                <option value="Residential">Residential</option>
                <option value="Commercial">Commercial</option>
                <option value="Industrial">Industrial</option>
                <option value="Agricultural">Agricultural</option>
                <option value="Municipal">Municipal</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Tariff</label>
              <select {...register("tariff_category")} className="w-full rounded-lg border border-[#E5EAE7] px-2.5 py-2 text-sm">
                <option value="LT-1 Domestic">LT-1 Domestic</option>
                <option value="LT-2 Commercial">LT-2 Commercial</option>
                <option value="HT-1 Industrial">HT-1 Industrial</option>
                <option value="LT-3 Agriculture">LT-3 Agriculture</option>
                <option value="Public Utility">Public Utility</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Status</label>
              <select {...register("account_status")} className="w-full rounded-lg border border-[#E5EAE7] px-2.5 py-2 text-sm">
                <option value="Active">Active</option>
                <option value="Suspended">Suspended</option>
                <option value="Deactivated">Deactivated</option>
                <option value="Pending">Pending</option>
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-xs font-medium">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857]">
              {isSubmitting ? "Saving..." : editing ? "Update Consumer" : "Create Consumer"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
