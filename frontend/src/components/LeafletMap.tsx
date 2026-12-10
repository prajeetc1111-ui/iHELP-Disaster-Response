import React, { useEffect, useRef } from "react";
import L from "leaflet";
import type {
  DeliveryAllocation,
  RouteSegmentItem,
  ScenarioLocation,
  SocialReport,
  VehicleItem,
} from "../types";

export interface MapWarehouse {
  id: number;
  name: string;
  code: string;
  lat: number;
  lng: number;
  status: string;
}

interface LeafletMapProps {
  center: [number, number];
  zoom?: number;
  heightClass?: string;
  disasterRadiusKm?: number;
  disasterType?: string;
  warehouses?: MapWarehouse[];
  locations?: ScenarioLocation[];
  vehicles?: Partial<VehicleItem & { lat?: number; lng?: number }>[];
  routes?: RouteSegmentItem[];
  allocations?: DeliveryAllocation[];
  socialReports?: SocialReport[];
  showBypassRoutes?: boolean;
  onMapClick?: (lat: number, lng: number) => void;
  selectedPin?: [number, number] | null;
}

function makeDivIcon(html: string, size = 28): L.DivIcon {
  return L.divIcon({
    html,
    className: "",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

export const LeafletMap: React.FC<LeafletMapProps> = ({
  center,
  zoom = 9,
  heightClass = "h-[440px]",
  disasterRadiusKm,
  disasterType = "flood",
  warehouses = [],
  locations = [],
  vehicles = [],
  routes = [],
  allocations = [],
  socialReports = [],
  showBypassRoutes = true,
  onMapClick,
  selectedPin,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center,
      zoom,
      zoomControl: true,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  // Attach click handler cleanly
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const handler = (e: L.LeafletMouseEvent) => {
      if (onMapClick) {
        onMapClick(Number(e.latlng.lat.toFixed(5)), Number(e.latlng.lng.toFixed(5)));
      }
    };
    map.on("click", handler);
    return () => {
      map.off("click", handler);
    };
  }, [onMapClick]);

  // Recenter only when scenario center shifts significantly
  const prevCenterRef = useRef<string>("");
  useEffect(() => {
    const key = `${center[0].toFixed(2)}_${center[1].toFixed(2)}`;
    if (mapRef.current && prevCenterRef.current !== key) {
      mapRef.current.setView(center, zoom);
      prevCenterRef.current = key;
    }
  }, [center, zoom]);

  // Render overlays
  useEffect(() => {
    const group = layerGroupRef.current;
    if (!group) return;
    group.clearLayers();

    // 1. Disaster impact zone circle
    if (disasterRadiusKm && disasterRadiusKm > 0) {
      const colorMap: Record<string, string> = {
        flood: "#2563eb",
        cyclone: "#7c3aed",
        wildfire: "#ea580c",
        earthquake: "#dc2626",
      };
      const c = colorMap[disasterType] || "#2563eb";
      L.circle(center, {
        radius: disasterRadiusKm * 1000,
        color: c,
        weight: 1.5,
        dashArray: "6 6",
        fillColor: c,
        fillOpacity: 0.08,
      })
        .bindPopup(`<b>Disaster Impact Zone</b><br/>Type: ${disasterType.toUpperCase()}<br/>Radius: ${disasterRadiusKm} km`)
        .addTo(group);
    }

    // 2. Route segments (including blocked/flooded roads & bypasses)
    routes.forEach((seg) => {
      if (!seg.waypoints || seg.waypoints.length < 2) return;
      const isBlocked = seg.status === "blocked";
      const isFlooded = seg.status === "flooded";
      const color = isBlocked
        ? "#dc2626"
        : isFlooded
          ? "#f59e0b"
          : seg.mode === "water"
            ? "#0891b2"
            : seg.mode === "air"
              ? "#7c3aed"
              : "#3b82f6";

      L.polyline(seg.waypoints as L.LatLngExpression[], {
        color,
        weight: isBlocked ? 3 : 3.5,
        opacity: 0.78,
        dashArray: isBlocked ? "6 6" : seg.mode === "air" ? "8 6" : undefined,
      })
        .bindPopup(
          `<div class="text-xs"><b>${seg.name}</b><br/>Mode: ${seg.mode.toUpperCase()} | Status: <b>${seg.status.toUpperCase()}</b><br/>Distance: ${seg.distance_km} km | ETA: ${seg.current_time_min} min</div>`
        )
        .addTo(group);

      if (showBypassRoutes && seg.bypass_waypoints && seg.bypass_waypoints.length >= 2) {
        L.polyline(seg.bypass_waypoints as L.LatLngExpression[], {
          color: "#10b981",
          weight: 3,
          dashArray: "4 6",
          opacity: 0.9,
        })
          .bindPopup(`<b>Recommended Bypass Corridor</b><br/>Safe alternate for: ${seg.name}`)
          .addTo(group);
      }
    });

    // 3. Active allocation routes
    allocations.forEach((a) => {
      if (!a.route_waypoints || a.route_waypoints.length < 2 || a.status === "delivered") return;
      const color =
        a.status === "delayed"
          ? "#f59e0b"
          : a.route_mode === "air"
            ? "#8b5cf6"
            : a.route_mode === "water"
              ? "#06b6d4"
              : "#2563eb";
      L.polyline(a.route_waypoints as L.LatLngExpression[], {
        color,
        weight: 4,
        opacity: 0.85,
        dashArray: a.route_mode === "air" ? "6 5" : undefined,
      })
        .bindPopup(
          `<div class="text-xs"><b>Active Shipment #${a.id}</b><br/>${a.warehouse_name} &rarr; ${a.location_name}<br/>Cargo: ${a.quantity_allocated} &times; ${a.item_name}<br/>Vehicle: ${a.vehicle_callsign} (${a.progress_pct}%)</div>`
        )
        .addTo(group);
    });

    // 4. Warehouses
    warehouses.forEach((wh) => {
      const icon = makeDivIcon(
        `<div style="background:#0f172a;color:#fff;border:2px solid #38bdf8;border-radius:6px;width:28px;height:28px;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;box-shadow:0 2px 6px rgba(0,0,0,0.35);">WH</div>`,
        28
      );
      L.marker([wh.lat, wh.lng], { icon })
        .bindPopup(`<div class="text-xs"><b>${wh.name}</b><br/>Code: ${wh.code}<br/>Status: ${wh.status.toUpperCase()}</div>`)
        .addTo(group);
    });

    // 5. Emergency Locations
    locations.forEach((loc) => {
      const bg =
        loc.location_type === "hospital"
          ? "#dc2626"
          : loc.location_type === "shelter"
            ? "#059669"
            : loc.location_type === "relief_camp"
              ? "#d97706"
              : "#7c3aed";
      const label =
        loc.location_type === "hospital"
          ? "H"
          : loc.location_type === "shelter"
            ? "S"
            : loc.location_type === "relief_camp"
              ? "C"
              : "!";
      const ring = loc.accessibility_status === "cut_off" ? "border:2px dashed #fef08a;" : "border:2px solid #fff;";
      const icon = makeDivIcon(
        `<div style="background:${bg};color:#fff;${ring}border-radius:9999px;width:26px;height:26px;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;box-shadow:0 2px 6px rgba(0,0,0,0.35);">${label}</div>`,
        26
      );
      L.marker([loc.lat, loc.lng], { icon })
        .bindPopup(
          `<div class="text-xs"><b>${loc.name}</b><br/>Type: ${loc.location_type.replace("_", " ")}<br/>Access: <b>${loc.accessibility_status.toUpperCase()}</b><br/>Affected Pop: ${loc.population_affected.toLocaleString()}<br/>Priority: P${loc.priority_level}</div>`
        )
        .addTo(group);
    });

    // 6. Social Media Reports on map
    socialReports.forEach((rep) => {
      if (rep.lat == null || rep.lng == null) return;
      const bg = rep.verification_status === "verified" ? "#0ea5e9" : "#f97316";
      const icon = makeDivIcon(
        `<div style="background:${bg};color:#fff;border:2px solid #fff;border-radius:4px;width:20px;height:20px;display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:700;box-shadow:0 2px 4px rgba(0,0,0,0.3);">SOS</div>`,
        20
      );
      L.marker([rep.lat, rep.lng], { icon })
        .bindPopup(
          `<div class="text-xs max-w-[220px]"><b>${rep.author_handle}</b> (${rep.verification_status.toUpperCase()})<br/><i>${rep.incident_category}</i> — Needs: ${rep.detected_needs.join(", ")}<br/>"${rep.raw_text.slice(0, 110)}..."</div>`
        )
        .addTo(group);
    });

    // 7. Vehicles
    vehicles.forEach((v) => {
      const lat = v.current_lat ?? v.lat;
      const lng = v.current_lng ?? v.lng;
      if (lat == null || lng == null) return;
      const isActive = v.status === "in_transit" || v.status === "delayed";
      const bg =
        v.status === "delayed"
          ? "#f59e0b"
          : v.transport_mode === "air"
            ? "#7c3aed"
            : v.transport_mode === "water"
              ? "#0891b2"
              : "#1d4ed8";
      const glyph = v.transport_mode === "air" ? "✈" : v.transport_mode === "water" ? "⛵" : "🚚";
      const pulse = isActive ? "box-shadow:0 0 0 4px rgba(59,130,246,0.35),0 2px 6px rgba(0,0,0,0.4);" : "box-shadow:0 2px 5px rgba(0,0,0,0.3);";
      const icon = makeDivIcon(
        `<div style="background:${bg};color:#fff;border:2px solid #fff;border-radius:8px;width:28px;height:28px;display:flex;align-items:center;justify-content:center;font-size:13px;${pulse}">${glyph}</div>`,
        28
      );
      const cargoHtml =
        v.cargo_summary && v.cargo_summary.length > 0
          ? v.cargo_summary.map((c) => `${c.quantity} ${c.unit} ${c.item_name}`).join(", ")
          : "Standby / Empty";
      L.marker([lat, lng], { icon })
        .bindPopup(
          `<div class="text-xs"><b>${v.callsign}</b> (${v.vehicle_type})<br/>Status: <b>${(v.status || "available").toUpperCase()}</b> ${v.progress_pct ? `(${v.progress_pct}%)` : ""}<br/>Dest: ${v.destination_name || "Depot"}<br/>Cargo: ${cargoHtml}</div>`
        )
        .addTo(group);
    });

    // 8. User-selected pin (Scenario generator)
    if (selectedPin) {
      const icon = makeDivIcon(
        `<div style="background:#e11d48;color:#fff;border:2px solid #fff;border-radius:9999px;width:24px;height:24px;display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:800;box-shadow:0 2px 8px rgba(0,0,0,0.4);">+</div>`,
        24
      );
      L.marker(selectedPin, { icon })
        .bindPopup(`Selected Coordinates: ${selectedPin[0]}, ${selectedPin[1]}`)
        .addTo(group);
    }
  }, [
    center,
    disasterRadiusKm,
    disasterType,
    warehouses,
    locations,
    vehicles,
    routes,
    allocations,
    socialReports,
    showBypassRoutes,
    selectedPin,
  ]);

  return (
    <div
      ref={containerRef}
      className={`w-full rounded-xl border border-slate-200 overflow-hidden bg-slate-100 ${heightClass}`}
    />
  );
};
