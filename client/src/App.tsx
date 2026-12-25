import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Guide } from "./components/Guide";
import { Orrery } from "./components/Orrery";
import { PanelNav } from "./components/PanelNav";
import { useAstro } from "./lib/AstroContext";
import { useLayout } from "./lib/LayoutContext";
import { CityPanel } from "./panels/CityPanel";
import { ComparePanel } from "./panels/ComparePanel";
import { MapPanel } from "./panels/MapPanel";
import { MethodPanel } from "./panels/MethodPanel";
import { Overview } from "./panels/Overview";
import { Ranking } from "./panels/Ranking";

function EmptyChart() {
  const { status, error } = useAstro();
  return (
    <div className="flex h-full items-center justify-center p-8 text-center">
      <div className="rise max-w-sm">
        {status !== "error" && <Orrery fast={false} />}
        {status === "error" ? (
          <p className="text-madder-deep" role="alert">
            {error}
          </p>
        ) : (
          <>
            <h2 className="mt-4 text-xl">Your chart appears here</h2>
            <p className="mt-2 font-serif text-ink-soft">
              Enter your birth details to see the places your chart favours.
            </p>
          </>
        )}
      </div>
    </div>
  );
}

/** Covers both halves (and the mobile tab bar) so the wait is visible from the Guide too. */
function CalculatingOverlay() {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-paper/90 p-8 text-center backdrop-blur-sm"
      role="status"
      aria-live="polite"
      data-testid="calculating-overlay"
    >
      <div className="rise max-w-sm">
        <Orrery fast />
        <p className="mt-4 font-display text-xl">Calculating your chart</p>
      </div>
    </div>
  );
}

export function App() {
  const { status } = useAstro();
  const { mobileView, setMobileView } = useLayout();
  const ready = status === "ready";
  const { pathname } = useLocation();

  return (
    <div className="relative z-10 flex h-full flex-col pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)] pt-[env(safe-area-inset-top)] split:flex-row">
      <aside
        className={`min-h-0 flex-1 border-rule bg-paper/40 split:order-none split:block split:w-1/2 split:flex-none split:border-r ${
          mobileView === "guide" ? "rise block" : "hidden"
        }`}
        aria-label="Guide"
      >
        <Guide />
      </aside>
      <main
        className={`min-h-0 flex-1 flex-col bg-paper/55 split:flex split:w-1/2 split:flex-none ${
          mobileView === "chart" ? "flex" : "hidden"
        }`}
        aria-label="Chart"
      >
        {ready ? (
          <>
            <PanelNav />
            <div key={pathname} className="rise min-h-0 flex-1">
              <Routes>
                <Route path="/" element={<Overview />} />
                <Route path="/map" element={<MapPanel />} />
                <Route path="/ranking" element={<Ranking />} />
                <Route path="/city/:id" element={<CityPanel />} />
                <Route path="/place" element={<CityPanel />} />
                <Route path="/compare" element={<ComparePanel />} />
                <Route path="/method" element={<MethodPanel />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </div>
          </>
        ) : (
          <EmptyChart />
        )}
      </main>
      {/* Thumb-reachable switch between the two halves on narrow or short screens. */}
      <div
        className="flex shrink-0 gap-2 border-t border-rule bg-sheet/95 px-3 pb-[max(0.5rem,env(safe-area-inset-bottom))] pt-2 split:hidden short:pt-1"
        role="tablist"
        aria-label="View"
      >
        {(["guide", "chart"] as const).map((view) => (
          <button
            key={view}
            role="tab"
            aria-selected={mobileView === view}
            className={`chip flex-1 short:min-h-[2.25rem] short:py-1 ${mobileView === view ? "chip-on" : "border-transparent text-ink-soft"}`}
            onClick={() => setMobileView(view)}
          >
            <span aria-hidden="true">{view === "guide" ? "☾ " : "✦ "}</span>
            {view === "guide" ? "Guide" : "Chart"}
          </button>
        ))}
      </div>
      {status === "loading" && <CalculatingOverlay />}
    </div>
  );
}
