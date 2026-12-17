import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bell,
  Clock,
  Cpu,
  LogOut,
  Menu,
  Radio,
  Search,
  UserCheck,
} from "lucide-react";
import { api } from "../../lib/api";
import { useAuth } from "../../context/AuthContext";
import { useMode } from "../../context/ModeContext";

export default function TopBar({ onOpenMobile }) {
  const navigate = useNavigate();
  const { user, signOut, canEditOperations } = useAuth();
  const { operatingMode, setOperatingMode, modeLoading } = useMode();

  const [now, setNow] = useState(() => new Date());
  const [searchTerm, setSearchTerm] = useState("");
  const [searchResults, setSearchResults] = useState(null);
  const [unreadAlerts, setUnreadAlerts] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifOpen, setNotifOpen] = useState(false);

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    let active = true;
    async function loadNotifs() {
      try {
        const { data } = await api.get("/alerts", {
          params: { mode: operatingMode, limit: 5, is_resolved: false },
        });
        if (active) {
          setUnreadAlerts(data.items || []);
          setUnreadCount(data.unread_count || 0);
        }
      } catch {
        // ignore transient error
      }
    }
    loadNotifs();
    const poll = setInterval(loadNotifs, 15000);
    return () => {
      active = false;
      clearInterval(poll);
    };
  }, [operatingMode]);

  useEffect(() => {
    const q = searchTerm.trim();
    if (!q) {
      setSearchResults(null);
      return;
    }
    const handle = setTimeout(async () => {
      try {
        const { data } = await api.get("/search", {
          params: { q, mode: operatingMode },
        });
        setSearchResults(data);
      } catch {
        setSearchResults(null);
      }
    }, 250);
    return () => clearTimeout(handle);
  }, [searchTerm, operatingMode]);

  const handleModeToggle = async (target) => {
    if (!canEditOperations || target === operatingMode || modeLoading) return;
    await setOperatingMode(target);
  };

  const hasSearchHits =
    searchResults &&
    (searchResults.consumers.length > 0 ||
      searchResults.meters.length > 0 ||
      searchResults.anomalies.length > 0 ||
      searchResults.inspections.length > 0 ||
      searchResults.alerts.length > 0);

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-[#E5EAE7] bg-white px-4 sm:px-6">
      <div className="flex flex-1 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobile}
          className="rounded-lg border border-[#E5EAE7] p-2 text-[#17221D] hover:bg-[#ECFDF5] lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Global Search */}
        <div className="relative w-full max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A6D63]" />
          <input
            type="search"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search meter ID, consumer, case, or alert..."
            className="w-full rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] py-2 pl-9 pr-3 text-sm text-[#17221D] placeholder-[#6B7D73] focus:border-[#059669] focus:bg-white focus:outline-none"
          />
          {searchTerm.trim() && searchResults && (
            <div className="absolute left-0 right-0 top-11 z-40 max-h-80 overflow-y-auto rounded-xl border border-[#E5EAE7] bg-white p-2 shadow-lg">
              {!hasSearchHits ? (
                <p className="px-3 py-2 text-xs text-[#5A6D63]">No matches in current mode.</p>
              ) : (
                ["consumers", "meters", "anomalies", "inspections", "alerts"].map((group) =>
                  searchResults[group]?.length ? (
                    <div key={group} className="mb-2 last:mb-0">
                      <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-[#059669]">
                        {group}
                      </p>
                      {searchResults[group].map((hit) => (
                        <button
                          key={hit.id}
                          type="button"
                          onClick={() => {
                            setSearchTerm("");
                            setSearchResults(null);
                            navigate(hit.path);
                          }}
                          className="block w-full rounded-lg px-2.5 py-1.5 text-left text-xs text-[#17221D] hover:bg-[#ECFDF5]"
                        >
                          {hit.label}
                        </button>
                      ))}
                    </div>
                  ) : null
                )
              )}
            </div>
          )}
        </div>
      </div>

      {/* Right Controls: Mode Switch, Clock, Notifications, Profile */}
      <div className="flex items-center gap-2 sm:gap-3">
        <div
          className="hidden items-center rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-0.5 md:flex"
          role="group"
          aria-label="Operating Mode Switch"
        >
          <button
            type="button"
            disabled={!canEditOperations || modeLoading}
            onClick={() => handleModeToggle("simulation")}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold transition-colors ${
              operatingMode === "simulation"
                ? "bg-amber-500 text-white shadow-sm"
                : "text-[#4E6158] hover:text-[#17221D]"
            } disabled:cursor-not-allowed`}
            title={canEditOperations ? "Switch to Simulation Mode" : "Admin/Operator only"}
          >
            <Cpu className="h-3.5 w-3.5" />
            SIMULATION MODE
          </button>
          <button
            type="button"
            disabled={!canEditOperations || modeLoading}
            onClick={() => handleModeToggle("iot")}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold transition-colors ${
              operatingMode === "iot"
                ? "bg-[#059669] text-white shadow-sm"
                : "text-[#4E6158] hover:text-[#17221D]"
            } disabled:cursor-not-allowed`}
            title={canEditOperations ? "Switch to Live IoT Hardware Mode" : "Admin/Operator only"}
          >
            <Radio className="h-3.5 w-3.5" />
            LIVE IOT MODE
          </button>
        </div>

        {/* Date & Time */}
        <div className="hidden items-center gap-1.5 rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] px-2.5 py-1.5 text-xs text-[#4E6158] xl:flex">
          <Clock className="h-3.5 w-3.5 text-[#059669]" />
          <span>
            {now.toLocaleDateString(undefined, { month: "short", day: "2-digit" })} ·{" "}
            {now.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
          </span>
        </div>

        {/* Notifications */}
        <div className="relative">
          <button
            type="button"
            onClick={() => setNotifOpen((v) => !v)}
            className="relative rounded-lg border border-[#E5EAE7] bg-white p-2 text-[#4E6158] hover:bg-[#ECFDF5] hover:text-[#059669]"
            aria-label="Notifications"
          >
            <Bell className="h-4 w-4" />
            {unreadCount > 0 && (
              <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
                {unreadCount > 9 ? "9+" : unreadCount}
              </span>
            )}
          </button>
          {notifOpen && (
            <div className="absolute right-0 top-11 z-40 w-80 rounded-xl border border-[#E5EAE7] bg-white p-3 shadow-lg">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-semibold text-[#17221D]">
                  Latest Alerts ({operatingMode === "simulation" ? "Simulation" : "Live IoT"})
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen(false);
                    navigate("/alerts");
                  }}
                  className="text-xs font-medium text-[#059669] hover:underline"
                >
                  View all
                </button>
              </div>
              {unreadAlerts.length === 0 ? (
                <p className="py-4 text-center text-xs text-[#5A6D63]">No active alerts in this mode.</p>
              ) : (
                <div className="space-y-2">
                  {unreadAlerts.map((al) => (
                    <button
                      key={al.id}
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        navigate("/alerts");
                      }}
                      className="block w-full rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-2.5 text-left hover:bg-[#ECFDF5]"
                    >
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="font-semibold text-[#17221D]">{al.meter_code}</span>
                        <span className="font-medium text-amber-700">{al.priority}</span>
                      </div>
                      <p className="mt-0.5 line-clamp-2 text-xs text-[#4E6158]">{al.title}</p>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* User Profile */}
        <div className="flex items-center gap-2 rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] py-1 pl-2.5 pr-1.5">
          <UserCheck className="hidden h-4 w-4 text-[#059669] sm:block" />
          <div className="hidden text-left sm:block">
            <p className="max-w-[130px] truncate text-xs font-semibold text-[#17221D]">
              {user?.full_name || user?.email}
            </p>
            <p className="text-[10px] font-medium text-[#059669]">{user?.role}</p>
          </div>
          <button
            type="button"
            onClick={signOut}
            className="rounded-md p-1.5 text-[#4E6158] hover:bg-red-50 hover:text-red-700"
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </header>
  );
}
