import React from "react";
import { AlertCircle, CheckCircle2, Cpu, Database, Inbox, RefreshCw, X } from "lucide-react";

export function Card({ children, className = "" }) {
  return (
    <div
      className={`rounded-xl border border-[#E5EAE7] bg-white shadow-card ${className}`}
    >
      {children}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions, badge }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-xl font-semibold tracking-tight text-[#17221D] sm:text-2xl">
            {title}
          </h1>
          {badge}
        </div>
        {subtitle && (
          <p className="mt-1 text-sm text-[#4E6158]">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function KpiCard({ title, value, subtitle, icon: Icon, tone = "default" }) {
  const toneStyles = {
    default: "bg-[#ECFDF5] text-[#059669]",
    warning: "bg-amber-50 text-amber-700",
    danger: "bg-red-50 text-red-700",
    neutral: "bg-slate-100 text-slate-700",
  };
  return (
    <Card className="p-4 transition-all duration-150 hover:border-[#cbd8d1]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-[#5A6D63]">
            {title}
          </p>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-[#17221D]">
            {value}
          </p>
          {subtitle && (
            <p className="mt-1 text-xs text-[#5A6D63]">{subtitle}</p>
          )}
        </div>
        {Icon && (
          <div className={`rounded-lg p-2.5 ${toneStyles[tone] || toneStyles.default}`}>
            <Icon className="h-5 w-5" />
          </div>
        )}
      </div>
    </Card>
  );
}

export function RiskBadge({ risk }) {
  const map = {
    Normal: "bg-[#ECFDF5] text-[#047857] border-[#A7F3D0]",
    Low: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Medium: "bg-amber-50 text-amber-800 border-amber-200",
    High: "bg-orange-50 text-orange-800 border-orange-200",
    Critical: "bg-red-50 text-red-800 border-red-200",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        map[risk] || map.Normal
      }`}
    >
      {risk || "Normal"}
    </span>
  );
}

export function StatusBadge({ status }) {
  const normalized = String(status || "").toLowerCase();
  let style = "bg-slate-100 text-slate-700 border-slate-200";
  if (["online", "active", "resolved", "normal"].includes(normalized)) {
    style = "bg-[#ECFDF5] text-[#047857] border-[#A7F3D0]";
  } else if (["warning", "pending", "assigned", "under investigation", "under review"].includes(normalized)) {
    style = "bg-amber-50 text-amber-800 border-amber-200";
  } else if (["offline", "revoked", "deactivated", "critical", "suspended"].includes(normalized)) {
    style = "bg-red-50 text-red-800 border-red-200";
  } else if (["maintenance", "inconclusive", "dismissed"].includes(normalized)) {
    style = "bg-stone-100 text-stone-700 border-stone-200";
  }

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${style}`}
    >
      {status}
    </span>
  );
}

export function DataSourceBadge({ mode }) {
  const isSim = mode === "simulation";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
        isSim
          ? "border-amber-200 bg-amber-50 text-amber-800"
          : "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
      }`}
    >
      {isSim ? <Cpu className="h-3.5 w-3.5" /> : <Database className="h-3.5 w-3.5" />}
      {isSim ? "Simulated Data" : "Live Hardware IoT"}
    </span>
  );
}

export function LoadingState({ label = "Loading GridGuard telemetry..." }) {
  return (
    <Card className="flex flex-col items-center justify-center py-14 text-center">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-[#059669] border-t-transparent" />
      <p className="mt-3 text-sm font-medium text-[#4E6158]">{label}</p>
    </Card>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <Card className="border-red-200 bg-red-50/40 p-6">
      <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
        <div className="flex items-start gap-3">
          <AlertCircle className="mt-0.5 h-5 w-5 text-red-600" />
          <div>
            <p className="text-sm font-semibold text-red-900">Unable to load data</p>
            <p className="mt-0.5 text-xs text-red-700">{message}</p>
          </div>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Retry
          </button>
        )}
      </div>
    </Card>
  );
}

export function EmptyState({ title, description, action }) {
  return (
    <Card className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="rounded-full bg-[#ECFDF5] p-3 text-[#059669]">
        <Inbox className="h-6 w-6" />
      </div>
      <h3 className="mt-3 text-sm font-semibold text-[#17221D]">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-[#4E6158]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}

export function ToastBanner({ notice, onDismiss }) {
  if (!notice) return null;
  const isError = notice.type === "error";
  return (
    <div
      className={`mb-4 flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${
        isError
          ? "border-red-200 bg-red-50 text-red-800"
          : "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
      }`}
    >
      <div className="flex items-center gap-2">
        {isError ? <AlertCircle className="h-4 w-4" /> : <CheckCircle2 className="h-4 w-4" />}
        <span>{notice.message}</span>
      </div>
      <button type="button" onClick={onDismiss} className="rounded p-1 hover:bg-black/5">
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}

export function Modal({ open, title, onClose, children, maxWidth = "max-w-lg" }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#17221D]/40 p-4">
      <div className={`w-full ${maxWidth} rounded-2xl border border-[#E5EAE7] bg-white shadow-xl`}>
        <div className="flex items-center justify-between border-b border-[#E5EAE7] px-5 py-4">
          <h2 className="text-base font-semibold text-[#17221D]">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-[#4E6158] hover:bg-[#ECFDF5] hover:text-[#17221D]"
            aria-label="Close modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="max-h-[80vh] overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}
