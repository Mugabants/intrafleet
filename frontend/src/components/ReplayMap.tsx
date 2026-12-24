"use client";
import "maplibre-gl/dist/maplibre-gl.css";
import type { GeoJSONSource, Map as MlMap, Marker } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import type { ReplayPoint } from "@/lib/usage";
import { FALLBACK_CENTER, STYLES, fallbackStyle, makeEl } from "./FleetMap";
import { LogoMark } from "./Logo";

const line = (pts: [number, number][]) => ({
  type: "FeatureCollection" as const,
  features: pts.length > 1 ? [{ type: "Feature" as const, properties: {}, geometry: { type: "LineString" as const, coordinates: pts } }] : [],
});

function pin(text: string) {
  const el = document.createElement("div");
  el.className = "rp-pin";
  el.textContent = text;
  return el;
}

/** A recorded path with the vehicle somewhere along it. `index` is the last point passed. */
export default function ReplayMap({
  label,
  points,
  index,
  at,
  course,
  moving,
  follow,
  theme,
  accent,
  className,
}: {
  label: string;
  points: ReplayPoint[];
  index: number;
  at: [number, number] | null;
  course: number;
  moving: boolean;
  follow: boolean;
  theme: "dark" | "light";
  accent: string;
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const lib = useRef<typeof import("maplibre-gl") | null>(null);
  const vehicle = useRef<Marker | null>(null);
  const [version, setVersion] = useState(0); // goes up each time the map's layers are ready to draw on
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const ml = await import("maplibre-gl");
      if (cancelled || !box.current) return;
      lib.current = ml;
      const m = new ml.Map({
        container: box.current, style: STYLES[theme], center: FALLBACK_CENTER, zoom: 11,
        attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false,
      });
      m.touchZoomRotate.disableRotation();
      m.addControl(new ml.NavigationControl({ showCompass: false }), "bottom-right");
      let usingFallback = false;
      m.on("error", () => {
        if (usingFallback || m.isStyleLoaded()) return;
        usingFallback = true;
        setFailed(true);
        m.setStyle(fallbackStyle(theme));
      });
      m.on("style.load", () => {
        if (m.getSource("path")) return;
        const layout = { "line-cap": "round" as const, "line-join": "round" as const };
        m.addSource("path", { type: "geojson", data: line([]) });
        m.addSource("done", { type: "geojson", data: line([]) });
        m.addLayer({ id: "path", type: "line", source: "path", layout, paint: { "line-color": accent, "line-opacity": 0.55, "line-width": 4 } });
        m.addLayer({ id: "done", type: "line", source: "done", layout, paint: { "line-color": accent, "line-width": 6 } });
        setVersion((n) => n + 1);
      });
      map.current = m;
    })().catch(() => setFailed(true));
    return () => {
      cancelled = true;
      map.current?.remove(); // takes its markers with it
      map.current = null;
      vehicle.current = null;
    };
    // the page gives this component a new key when the theme changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- a new path: draw it, mark its ends, fit it in view ----
  useEffect(() => {
    const m = map.current;
    const ml = lib.current;
    if (!version || !m || !ml) return;
    const pts = points.map((p) => [p[0], p[1]] as [number, number]);
    (m.getSource("path") as GeoJSONSource | undefined)?.setData(line(pts));
    if (!pts.length) return;
    const ends = [
      new ml.Marker({ element: pin("Start"), anchor: "bottom", offset: [0, -10] }).setLngLat(pts[0]!).addTo(m),
      new ml.Marker({ element: pin("End"), anchor: "top", offset: [0, 10] }).setLngLat(pts[pts.length - 1]!).addTo(m),
    ];
    const b = new ml.LngLatBounds();
    pts.forEach((p) => b.extend(p));
    m.fitBounds(b, { padding: 60, maxZoom: 16, duration: 0 });
    return () => ends.forEach((e) => e.remove());
  }, [points, version]);

  // ---- the part already driven ----
  useEffect(() => {
    if (!version) return;
    const pts = points.slice(0, index + 1).map((p) => [p[0], p[1]] as [number, number]);
    (map.current?.getSource("done") as GeoJSONSource | undefined)?.setData(line(pts));
  }, [points, index, version]);

  // ---- the vehicle ----
  const [lon, lat] = at ?? [null, null];
  useEffect(() => {
    const m = map.current;
    const ml = lib.current;
    if (!version || !m || !ml) return;
    if (lon === null || lat === null) {
      vehicle.current?.remove();
      vehicle.current = null;
      return;
    }
    if (!vehicle.current) {
      const el = makeEl();
      el.dataset.selected = "true";
      el.style.cursor = "default";
      vehicle.current = new ml.Marker({ element: el }).setLngLat([lon, lat]).addTo(m);
    }
    const el = vehicle.current.getElement();
    vehicle.current.setLngLat([lon, lat]);
    el.style.setProperty("--c", moving ? "#3fb950" : "#6b8aa8");
    el.style.setProperty("--r", `${course}deg`);
    el.dataset.moving = String(moving);
    el.querySelector(".vm-label")!.textContent = label;
    if (follow) m.setCenter([lon, lat]);
  }, [lon, lat, course, moving, label, follow, version]);

  return (
    <div className={`relative ${theme === "light" ? "map-light" : "map-dark"} ${className ?? ""}`}>
      <div ref={box} className="absolute inset-0 h-full w-full" />
      {!version && !failed && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-ops-soft text-sm text-ops-muted">
          <LogoMark size={48} animated />
          Loading map…
        </div>
      )}
      {failed && (
        <div role="status" className="absolute left-3 top-3 rounded border border-ops-line bg-ops-panel px-3 py-2 text-xs text-ops-muted">
          Street map couldn&apos;t load, showing the path on a plain background.
        </div>
      )}
    </div>
  );
}
