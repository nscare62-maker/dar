import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CircleMarker, MapContainer, Popup, TileLayer, useMapEvents } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { MapPin, Search } from "lucide-react";
import { api } from "../lib/api";
import { extractErrorMessage } from "../lib/formatters";
import { useAuth } from "../context/AuthContext";
import { useMode } from "../context/ModeContext";
import {
  Card,
  DataSourceBadge,
  ErrorState,
  LoadingState,
  Modal,
  PageHeader,
  RiskBadge,
  StatusBadge,
  ToastBanner,
} from "../components/ui/Primitives";

const TILE_URL =
  import.meta.env.VITE_MAP_TILE_URL || "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTR =
  import.meta.env.VITE_MAP_ATTRIBUTION || "&copy; OpenStreetMap contributors";

function MapClickPicker({ active, onPick }) {
  useMapEvents({
    click(e) {
      if (active) {
        onPick(e.latlng.lat, e.latlng.lng);
      }
    },
  });
  return null;
}

function markerColor(meter) {
  if (meter.status === "Offline") return "#DC2626";
  if (
    meter.status === "Warning" ||
    ["Medium", "High", "Critical"].includes(meter.latest_risk_category)
  ) {
    return "#D97706";
  }
  return "#059669";
}

export default function MapViewPage() {
  const { operatingMode } = useMode();
  const { canEditOperations } = useAuth();

  const [meters, setMeters] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(null);

  const [coordModalMeter, setCoordModalMeter] = useState(null);
  const [latInput, setLatInput] = useState("");
  const [lngInput, setLngInput] = useState("");
  const [locLabel, setLocLabel] = useState("");
  const [pickingMeterId, setPickingMeterId] = useState("");

  const loadMeters = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get("/meters", {
        params: { mode: operatingMode, search: search.trim() || undefined },
      });
      setMeters(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to load meter locations."));
    } finally {
      setLoading(false);
    }
  }, [operatingMode, search]);

  useEffect(() => {
    loadMeters();
  }, [loadMeters]);

  const mappedMeters = meters.filter(
    (m) => m.latitude !== null && m.longitude !== null
  );
  const unmappedMeters = meters.filter(
    (m) => m.latitude === null || m.longitude === null
  );

  const defaultCenter =
    mappedMeters.length > 0
      ? [mappedMeters[0].latitude, mappedMeters[0].longitude]
      : [20.5937, 78.9629];

  const openCoordModal = (meter) => {
    setCoordModalMeter(meter);
    setLatInput(meter.latitude !== null ? String(meter.latitude) : "");
    setLngInput(meter.longitude !== null ? String(meter.longitude) : "");
    setLocLabel(meter.location_label || "");
  };

  const saveCoordinates = async (e) => {
    e.preventDefault();
    if (!coordModalMeter) return;
    const lat = Number(latInput);
    const lng = Number(lngInput);
    if (Number.isNaN(lat) || Number.isNaN(lng) || lat < -90 || lat > 90 || lng < -180 || lng > 180) {
      setNotice({ type: "error", message: "Enter valid latitude (-90..90) and longitude (-180..180)." });
      return;
    }
    try {
      await api.put(`/meters/${coordModalMeter.id}/coordinates`, {
        latitude: lat,
        longitude: lng,
        location_label: locLabel,
      });
      setNotice({ type: "success", message: `Saved verified coordinates for ${coordModalMeter.meter_code}.` });
      setCoordModalMeter(null);
      setPickingMeterId("");
      await loadMeters();
    } catch (err) {
      setNotice({ type: "error", message: extractErrorMessage(err) });
    }
  };

  const handleMapClickPick = (lat, lng) => {
    const target = meters.find((m) => m.id === pickingMeterId);
    if (!target) return;
    setCoordModalMeter(target);
    setLatInput(lat.toFixed(6));
    setLngInput(lng.toFixed(6));
    setLocLabel(target.location_label || "");
    setPickingMeterId("");
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Geographic Meter Map"
        subtitle="OpenStreetMap view of registered meter coordinates. Coordinates are never invented automatically; authorized staff can assign verified positions."
        badge={<DataSourceBadge mode={operatingMode} />}
      />

      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      <Card className="p-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="relative w-full max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A6D63]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter markers by meter ID or location..."
              className="w-full rounded-lg border border-[#E5EAE7] py-2 pl-9 pr-3 text-sm focus:border-[#059669] focus:outline-none"
            />
          </div>
          <div className="flex flex-wrap items-center gap-4 text-xs text-[#4E6158]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-3 w-3 rounded-full bg-[#059669]" /> Normal
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-3 w-3 rounded-full bg-[#D97706]" /> Suspicious / Warning
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-3 w-3 rounded-full bg-[#DC2626]" /> Offline
            </span>
          </div>
        </div>
      </Card>

      {loading && meters.length === 0 ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={loadMeters} />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card className="overflow-hidden lg:col-span-2">
            {pickingMeterId && (
              <div className="border-b border-[#A7F3D0] bg-[#ECFDF5] px-4 py-2 text-xs font-medium text-[#047857]">
                Click anywhere on the map to set coordinates for the selected meter, or{" "}
                <button type="button" onClick={() => setPickingMeterId("")} className="underline">
                  cancel
                </button>.
              </div>
            )}
            <div className="h-[460px] w-full">
              <MapContainer center={defaultCenter} zoom={mappedMeters.length > 0 ? 12 : 4} className="h-full w-full">
                <TileLayer url={TILE_URL} attribution={TILE_ATTR} />
                <MapClickPicker active={Boolean(pickingMeterId)} onPick={handleMapClickPick} />
                {mappedMeters.map((m) => (
                  <CircleMarker
                    key={m.id}
                    center={[m.latitude, m.longitude]}
                    radius={10}
                    pathOptions={{
                      color: markerColor(m),
                      fillColor: markerColor(m),
                      fillOpacity: 0.78,
                    }}
                  >
                    <Popup>
                      <div className="min-w-[180px] space-y-1.5 text-xs">
                        <div className="font-semibold text-[#17221D]">{m.meter_code}</div>
                        <div>Consumer: {m.consumer_name || "Feeder / Unassigned"}</div>
                        <div className="flex items-center gap-1.5">
                          <StatusBadge status={m.status} />
                          <RiskBadge risk={m.latest_risk_category || "Normal"} />
                        </div>
                        <div className="pt-1 flex items-center gap-2">
                          <Link to={`/meters/${m.id}`} className="font-semibold text-[#059669] hover:underline">
                            Open Meter Details
                          </Link>
                          {canEditOperations && (
                            <button
                              type="button"
                              onClick={() => openCoordModal(m)}
                              className="text-[#4E6158] hover:underline"
                            >
                              Edit GPS
                            </button>
                          )}
                        </div>
                      </div>
                    </Popup>
                  </CircleMarker>
                ))}
              </MapContainer>
            </div>
          </Card>

          <Card className="flex flex-col p-4">
            <h2 className="text-sm font-semibold text-[#17221D]">
              Meter Coordinates Registry
            </h2>
            <p className="mt-1 text-xs text-[#5A6D63]">
              {mappedMeters.length} mapped · {unmappedMeters.length} without configured GPS coordinates
            </p>
            <div className="mt-4 flex-1 space-y-2.5 overflow-y-auto max-h-[390px]">
              {meters.map((m) => {
                const hasCoords = m.latitude !== null && m.longitude !== null;
                return (
                  <div key={m.id} className="rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <Link to={`/meters/${m.id}`} className="font-semibold text-[#059669] hover:underline">
                        {m.meter_code}
                      </Link>
                      <StatusBadge status={m.status} />
                    </div>
                    <p className="mt-1 text-[#4E6158]">{m.consumer_name || m.location_label || "Unassigned"}</p>
                    <p className="mt-1 text-[11px] text-[#5A6D63]">
                      {hasCoords ? `${m.latitude}, ${m.longitude}` : "Coordinates not configured"}
                    </p>
                    {canEditOperations && (
                      <div className="mt-2 flex gap-2">
                        <button
                          type="button"
                          onClick={() => openCoordModal(m)}
                          className="inline-flex items-center gap-1 rounded border border-[#E5EAE7] bg-white px-2 py-1 text-[11px] font-medium hover:bg-[#ECFDF5]"
                        >
                          <MapPin className="h-3 w-3 text-[#059669]" />
                          {hasCoords ? "Update Coordinates" : "Set Coordinates"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setPickingMeterId(m.id)}
                          className="rounded border border-[#E5EAE7] bg-white px-2 py-1 text-[11px] font-medium hover:bg-[#ECFDF5]"
                        >
                          Pick on Map
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </Card>
        </div>
      )}

      <Modal
        open={Boolean(coordModalMeter)}
        title={`Set Verified Coordinates · ${coordModalMeter?.meter_code || ""}`}
        onClose={() => setCoordModalMeter(null)}
      >
        <form onSubmit={saveCoordinates} className="space-y-3.5">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium">Latitude</label>
              <input
                type="number"
                step="0.000001"
                value={latInput}
                onChange={(e) => setLatInput(e.target.value)}
                required
                placeholder="e.g. 28.613939"
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Longitude</label>
              <input
                type="number"
                step="0.000001"
                value={lngInput}
                onChange={(e) => setLngInput(e.target.value)}
                required
                placeholder="e.g. 77.209021"
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Location Label</label>
            <input
              type="text"
              value={locLabel}
              onChange={(e) => setLocLabel(e.target.value)}
              className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCoordModalMeter(null)} className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-xs font-medium">
              Cancel
            </button>
            <button type="submit" className="rounded-lg bg-[#059669] px-4 py-2 text-xs font-semibold text-white hover:bg-[#047857]">
              Save Coordinates
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
