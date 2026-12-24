"use client";
import "maplibre-gl/dist/maplibre-gl.css";
import type { GeoJSONSource, Map as MlMap, Marker } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import type { LiveVehicle } from "@/lib/api";
import { STATUS_COLOR } from "@/lib/format";
import type { Trails } from "@/lib/useTrails";
import { LogoMark } from "./Logo";

export const STYLES = {
  dark: process.env.NEXT_PUBLIC_MAP_STYLE || "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
  light: process.env.NEXT_PUBLIC_MAP_STYLE_LIGHT || "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
};
export const FALLBACK_CENTER: [number, number] = [31.0522, -17.8292]; // Harare, lon/lat
const LABEL_ZOOM = 12.5;
export const fallbackStyle = (theme: "dark" | "light") => ({
  version: 8 as const,
  sources: {},
  layers: [{ id: "bg", type: "background" as const, paint: { "background-color": theme === "dark" ? "#141413" : "#e8ecf2" } }],
});

type Props = {
  vehicles: LiveVehicle[];
  trails?: Trails;
  selectedId?: string | null;
  onSelect?: (id: string | null) => void;
  follow?: boolean;
  /** How long a marker takes to glide to its new position. Match the polling interval. */
  glideMs: number;
  /** Status filter: vehicles not in this set are drawn faded. */
  visible?: Set<string>;
  scrollZoom?: boolean;
  className?: string;
  /** dark: landing page. light: the operations app. */
  theme?: "dark" | "light";
  /** Colour of the selected vehicle's trail. Defaults to the ops blue on light maps and brand gold on dark ones. */
  accent?: string;
};

type Anim = {
  marker: Marker;
  el: HTMLDivElement;
  from: [number, number];
  to: [number, number];
  fromCourse: number;
  toCourse: number;
  start: number;
  cur: [number, number];
  curCourse: number;
};

function lerpAngle(a: number, b: number, f: number) {
  const d = ((b - a + 540) % 360) - 180;
  return (a + d * f + 360) % 360;
}

/** The vehicle marker itself; FleetMap makes it a button, the replay only shows it. */
export function makeEl() {
  const el = document.createElement("div");
  el.className = "vm";
  el.innerHTML = '<span class="vm-arrow"></span><span class="vm-dot"></span><span class="vm-label"></span>';
  return el;
}

function makeButton(v: LiveVehicle, onClick: () => void) {
  const el = makeEl();
  el.setAttribute("role", "button");
  el.setAttribute("tabindex", "0");
  el.setAttribute("aria-label", `${v.registration}, ${v.status}`);
  el.addEventListener("click", (e) => {
    e.stopPropagation();
    onClick();
  });
  el.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onClick();
    }
  });
  return el;
}

export default function FleetMap({
  vehicles,
  trails,
  selectedId = null,
  onSelect,
  follow = false,
  glideMs,
  visible,
  scrollZoom = true,
  className,
  theme = "dark",
  accent,
}: Props) {
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MlMap | null>(null);
  const libRef = useRef<typeof import("maplibre-gl") | null>(null);
  const anims = useRef(new Map<string, Anim>());
  const fitted = useRef(false);
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [layersVersion, setLayersVersion] = useState(0);

  // ---- create map once ----
  useEffect(() => {
    let cancelled = false;
    let raf = 0;
    (async () => {
      const lib = await import("maplibre-gl");
      if (cancelled || !box.current) return;
      libRef.current = lib;
      const map = new lib.Map({
        container: box.current,
        style: STYLES[theme],
        center: FALLBACK_CENTER,
        zoom: 11.5,
        attributionControl: { compact: true },
        scrollZoom,
        dragRotate: false,
        pitchWithRotate: false,
      });
      map.touchZoomRotate.disableRotation();
      map.addControl(new lib.NavigationControl({ showCompass: false }), "bottom-right");
      let usingFallback = false;
      map.on("error", (e) => {
        // If the base map style can't be fetched, swap to a plain background so vehicles still show.
        if (!usingFallback && !map.isStyleLoaded()) {
          usingFallback = true;
          setFailed(e.error?.message ?? "Map tiles could not be loaded");
          map.setStyle(fallbackStyle(theme));
        }
      });
      map.on("click", () => onSelectRef.current?.(null));
      const syncLabels = () => box.current?.classList.toggle("show-labels", map.getZoom() >= LABEL_ZOOM);
      map.on("zoom", syncLabels);
      // style.load fires again after a fallback setStyle, so (re)create our layers each time
      map.on("style.load", () => {
        if (map.getSource("trails")) return;
        map.addSource("trails", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
        map.addLayer({
          id: "trails-all",
          type: "line",
          source: "trails",
          paint: { "line-color": theme === "light" ? "#344054" : "#ededea", "line-opacity": theme === "light" ? 0.22 : 0.18, "line-width": 1.5 },
          layout: { "line-cap": "round", "line-join": "round" },
        });
        map.addLayer({
          id: "trails-selected",
          type: "line",
          source: "trails",
          filter: ["==", ["get", "id"], ""],
          paint: { "line-color": accent ?? (theme === "light" ? "#2450c8" : "#d3af37"), "line-opacity": 0.9, "line-width": 3 },
          layout: { "line-cap": "round", "line-join": "round" },
        });
        syncLabels();
        setReady(true);
        setLayersVersion((n) => n + 1);
      });
      mapRef.current = map;

      // ---- animation loop: glide markers between polled positions ----
      const tick = (now: number) => {
        for (const a of anims.current.values()) {
          const f = Math.min(1, (now - a.start) / glideMs);
          if (f >= 1 && a.cur[0] === a.to[0] && a.cur[1] === a.to[1] && a.curCourse === a.toCourse) continue;
          a.cur = [a.from[0] + (a.to[0] - a.from[0]) * f, a.from[1] + (a.to[1] - a.from[1]) * f];
          a.curCourse = lerpAngle(a.fromCourse, a.toCourse, f);
          a.marker.setLngLat(a.cur);
          a.el.style.setProperty("--r", `${a.curCourse}deg`);
        }
        raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    })().catch((e: unknown) => setFailed(e instanceof Error ? e.message : "Map failed to load"));

    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      for (const a of anims.current.values()) a.marker.remove();
      anims.current.clear();
      mapRef.current?.remove();
      mapRef.current = null;
    };
    // glideMs/scrollZoom are fixed for the lifetime of a map instance
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- sync markers with incoming data ----
  useEffect(() => {
    const map = mapRef.current;
    const lib = libRef.current;
    if (!ready || !map || !lib) return;
    const now = performance.now();
    const seen = new Set<string>();

    for (const v of vehicles) {
      if (v.lat === null || v.lon === null) continue;
      seen.add(v.vehicle_id);
      const to: [number, number] = [v.lon, v.lat];
      let a = anims.current.get(v.vehicle_id);
      if (!a) {
        const id = v.vehicle_id;
        const el = makeButton(v, () => onSelectRef.current?.(id));
        const marker = new lib.Marker({ element: el }).setLngLat(to).addTo(map);
        const c = v.course ?? 0;
        a = { marker, el, from: to, to, fromCourse: c, toCourse: c, start: now, cur: to, curCourse: c };
        anims.current.set(id, a);
      } else {
        a.from = a.cur;
        a.to = to;
        a.fromCourse = a.curCourse;
        a.toCourse = v.course ?? a.curCourse;
        a.start = now;
      }
      const { el } = a;
      el.style.setProperty("--c", STATUS_COLOR[v.status]);
      el.dataset.moving = String(v.status === "moving" && v.course !== null);
      el.dataset.selected = String(v.vehicle_id === selectedId);
      el.dataset.dim = String(visible ? !visible.has(v.vehicle_id) : false);
      el.setAttribute("aria-label", `${v.registration}, ${v.status}`);
      const label = el.querySelector(".vm-label");
      if (label) label.textContent = v.registration;
    }
    for (const [id, a] of anims.current) {
      if (!seen.has(id)) {
        a.marker.remove();
        anims.current.delete(id);
      }
    }

    // first data: frame the whole fleet
    if (!fitted.current && seen.size) {
      const pts = vehicles.filter((v) => v.lat !== null && v.lon !== null) as (LiveVehicle & {
        lat: number;
        lon: number;
      })[];
      const b = new lib.LngLatBounds();
      pts.forEach((v) => b.extend([v.lon, v.lat]));
      map.fitBounds(b, { padding: 60, maxZoom: 14, duration: 0 });
      fitted.current = true;
    }
  }, [vehicles, ready, selectedId, visible]);

  // ---- follow the selected vehicle ----
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map || !follow || !selectedId) return;
    const v = vehicles.find((x) => x.vehicle_id === selectedId);
    if (!v || v.lat === null || v.lon === null) return;
    map.easeTo({ center: [v.lon, v.lat], duration: glideMs, easing: (t) => t, zoom: Math.max(map.getZoom(), 14) });
  }, [vehicles, follow, selectedId, ready, glideMs]);

  // ---- fly to a newly selected vehicle ----
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map || !selectedId) return;
    const a = anims.current.get(selectedId);
    if (a) map.easeTo({ center: a.cur, zoom: Math.max(map.getZoom(), 13.5), duration: 600 });
    // only when the selection changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, ready]);

  // ---- trails ----
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map || !trails) return;
    const src = map.getSource("trails") as GeoJSONSource | undefined;
    src?.setData({
      type: "FeatureCollection",
      features: Object.entries(trails)
        .filter(([, pts]) => pts.length > 1)
        .map(([id, pts]) => ({
          type: "Feature" as const,
          properties: { id },
          geometry: { type: "LineString" as const, coordinates: pts },
        })),
    });
    map.setFilter("trails-selected", ["==", ["get", "id"], selectedId ?? ""]);
  }, [trails, selectedId, ready, layersVersion]);

  return (
    <div className={`relative ${theme === "light" ? "map-light" : "map-dark"} ${className ?? ""}`}>
      {/* h/w as well as inset: MapLibre forces position: relative on its container */}
      <div ref={box} className="absolute inset-0 h-full w-full" />
      {!ready && !failed && (
        <div
          className={`absolute inset-0 flex flex-col items-center justify-center gap-3 text-sm ${
            theme === "light" ? "bg-ops-soft text-ops-muted" : "bg-panel text-muted"
          }`}
        >
          <LogoMark size={48} animated />
          Loading map…
        </div>
      )}
      {failed && (
        <div
          role="status"
          className={`absolute left-3 top-3 rounded border px-3 py-2 text-xs ${
            theme === "light" ? "border-ops-line bg-ops-panel text-ops-muted" : "border-line bg-panel text-muted"
          }`}
        >
          Street map couldn&apos;t load, showing vehicles on a plain background.
        </div>
      )}
    </div>
  );
}
