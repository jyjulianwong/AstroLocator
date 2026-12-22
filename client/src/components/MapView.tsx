import maplibregl from "maplibre-gl";
import { useEffect, useRef } from "react";
import { BODY_COLOURS } from "../lib/format";
import type { Angle, Body, GeoJsonCollection } from "../lib/types";

export interface Waypoint {
  key: string;
  name: string;
  latitude: number;
  longitude: number;
}

interface Props {
  geojson: GeoJsonCollection | null;
  /** Lines to draw; others are hidden. Undefined draws all. */
  visible?: Set<string>; // "sun:MC"
  waypoints?: Waypoint[];
  selectedKey?: string | null;
  onSelect?: (key: string) => void;
  className?: string;
  label: string;
  /** On touch screens, one finger scrolls the page and two move the map. */
  cooperative?: boolean;
}

const STYLE_URL = "https://tiles.openfreemap.org/styles/fiord";
// Used when the tile service can't be reached: lines and cities still render on a blank chart.
const FALLBACK_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: "background", type: "background", paint: { "background-color": "#14163A" } }],
};

const DASH: Record<Angle, number[] | undefined> = {
  MC: undefined,
  IC: [1, 1.6],
  AC: [4, 2],
  DC: [2, 2],
};

export default function MapView({ geojson, visible, waypoints = [], selectedKey, onSelect, className, label, cooperative }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markers = useRef<maplibregl.Marker[]>([]);
  const readyRef = useRef(false);

  // Create the map once.
  useEffect(() => {
    if (!container.current) return;
    const map = new maplibregl.Map({
      container: container.current,
      style: STYLE_URL,
      // The whole inhabited world, whatever the panel size.
      bounds: [[-180, -58], [180, 78]],
      fitBoundsOptions: { padding: 0 },
      minZoom: 0,
      // The owner wants motion on for everyone, whatever the system setting says.
      reduceMotion: false,
      cooperativeGestures: cooperative && window.matchMedia("(pointer: coarse)").matches,
      attributionControl: { compact: true },
      renderWorldCopies: true,
    });
    let fellBack = false;
    map.on("error", (event) => {
      // A failed base-style request leaves an unusable map: swap in the blank chart once.
      const message = String((event as { error?: Error }).error?.message ?? "");
      if (!fellBack && !readyRef.current && /style|fetch|Failed/i.test(message)) {
        fellBack = true;
        map.setStyle(FALLBACK_STYLE);
      }
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    mapRef.current = map;
    // A map built while its half of the screen is hidden has no size: frame the world once it does.
    let framed = container.current.clientWidth > 0;
    const observer = new ResizeObserver(() => {
      if (framed || !container.current?.clientWidth) return;
      framed = true;
      map.resize();
      map.fitBounds([[-180, -58], [180, 78]], { padding: 0, animate: false });
    });
    observer.observe(container.current);
    return () => {
      observer.disconnect();
      markers.current.forEach((m) => m.remove());
      map.remove();
      mapRef.current = null;
      readyRef.current = false;
    };
  }, []);

  // Planetary lines: one layer per (planet, angle) so filters and styling stay simple.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const draw = () => {
      readyRef.current = true;
      const existing = (map.getStyle()?.layers ?? []).filter((l) => l.id.startsWith("line:"));
      existing.forEach((l) => map.removeLayer(l.id));
      if (map.getSource("lines")) map.removeSource("lines");
      if (!geojson) return;
      map.addSource("lines", { type: "geojson", data: geojson as never });
      for (const feature of geojson.features) {
        const { body, angle } = feature.properties as { body: Body; angle: Angle };
        const key = `${body}:${angle}`;
        if (visible && !visible.has(key)) continue;
        map.addLayer({
          id: `line:${key}`,
          type: "line",
          source: "lines",
          filter: ["all", ["==", ["get", "body"], body], ["==", ["get", "angle"], angle]],
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": BODY_COLOURS[body],
            "line-width": angle === "MC" ? 2.6 : 1.9,
            "line-opacity": 0.9,
            ...(DASH[angle] ? { "line-dasharray": DASH[angle] } : {}),
          },
        });
      }
    };
    if (map.isStyleLoaded()) draw();
    else map.once("load", draw);
    map.on("styledata", () => {
      // After a style swap (fallback), redraw once the new style is ready.
      if (map.isStyleLoaded() && !map.getSource("lines") && geojson) draw();
    });
  }, [geojson, visible]);

  // City waypoints as real DOM buttons: keyboard reachable, and they settle in once.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    markers.current.forEach((m) => m.remove());
    markers.current = waypoints.map((w, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.setAttribute("aria-label", `${w.name}: open details`);
      button.dataset.testid = `waypoint-${w.key}`;
      const selected = w.key === selectedKey;
      button.className = "flex flex-col items-center";
      // The inner wrapper carries the one-time entrance; the button itself stays put.
      button.innerHTML = `<span class="waypoint-in flex flex-col items-center" style="animation-delay:${index * 60}ms"><span style="width:${selected ? 16 : 12}px;height:${selected ? 16 : 12}px" class="waypoint-dot block rounded-full border-2 border-sheet ${selected ? "bg-lagoon" : "bg-gold"}"></span><span class="mt-0.5 rounded bg-sheet/90 px-1 text-xs font-medium text-ink">${escapeHtml(w.name)}</span></span>`;
      button.addEventListener("click", (e) => {
        e.stopPropagation();
        onSelect?.(w.key);
      });
      return new maplibregl.Marker({ element: button, anchor: "top" })
        .setLngLat([w.longitude, w.latitude])
        .addTo(map);
    });
  }, [waypoints, selectedKey, onSelect]);

  return (
    <div
      ref={container}
      role="region"
      aria-label={label}
      className={className ?? "h-full w-full"}
      data-testid="map"
    />
  );
}

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}
