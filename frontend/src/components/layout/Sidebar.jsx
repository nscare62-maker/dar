import React from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  BarChart3,
  BellRing,
  ClipboardCheck,
  Cpu,
  FileSpreadsheet,
  Gauge,
  LayoutDashboard,
  MapPin,
  Settings,
  ShieldAlert,
  Users,
  X,
} from "lucide-react";

export const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/live-monitoring", label: "Live Monitoring", icon: Activity },
  { to: "/theft-detection", label: "Theft Detection", icon: ShieldAlert },
  { to: "/consumers", label: "Consumers", icon: Users },
  { to: "/meters", label: "Smart Meters", icon: Gauge },
  { to: "/alerts", label: "Alerts Center", icon: BellRing },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/reports", label: "Reports", icon: FileSpreadsheet },
  { to: "/map", label: "Map View", icon: MapPin },
  { to: "/inspections", label: "Inspections", icon: ClipboardCheck },
  { to: "/iot-devices", label: "IoT Devices", icon: Cpu },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function GridGuardLogo({ compact = false }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#059669] text-white shadow-sm">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.1">
          <path d="M12 2L4 5.5v6c0 5.1 3.4 9.7 8 10.9 4.6-1.2 8-5.8 8-10.9v-6L12 2z" />
          <path d="M13 7l-3.5 5H13l-1.5 5 4-5.5H12.5L13 7z" fill="currentColor" stroke="none" />
        </svg>
      </div>
      {!compact && (
        <div>
          <span className="block text-sm font-bold tracking-tight text-[#17221D]">
            GRIDGUARD <span className="text-[#059669]">AI</span>
          </span>
          <span className="block text-[10px] font-medium uppercase tracking-wider text-[#5A6D63]">
            Grid Integrity Monitor
          </span>
        </div>
      )}
    </div>
  );
}

export default function Sidebar({ mobileOpen, onCloseMobile }) {
  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-[#17221D]/40 lg:hidden"
          onClick={onCloseMobile}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-[#E5EAE7] bg-white transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-[#E5EAE7] px-5">
          <GridGuardLogo />
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-[#4E6158] hover:bg-[#ECFDF5] lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Primary Sidebar">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={onCloseMobile}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-[#ECFDF5] text-[#059669]"
                    : "text-[#4E6158] hover:bg-[#FAFCFB] hover:text-[#17221D]"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-[#E5EAE7] p-4">
          <div className="rounded-xl border border-[#E5EAE7] bg-[#FAFCFB] p-3">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#059669]">
              Advisory Policy
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-[#4E6158]">
              AI anomalies are investigation indicators only and never confirm electricity theft without field verification.
            </p>
          </div>
        </div>
      </aside>
    </>
  );
}
