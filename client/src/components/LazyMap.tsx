import { Suspense, lazy } from "react";
import type { Waypoint } from "./MapView";

export type { Waypoint };

// maplibre-gl is most of the bundle, so it loads only when a map is first shown.
const MapView = lazy(() => import("./MapView"));

export function LazyMap(props: React.ComponentProps<typeof MapView>) {
  return (
    <Suspense fallback={<div className="h-full w-full bg-paper" aria-label="Loading map" />}>
      <MapView {...props} />
    </Suspense>
  );
}
