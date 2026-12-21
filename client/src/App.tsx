import { useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Guide } from "./components/Guide";
import { PanelNav } from "./components/PanelNav";
import { useAstro } from "./lib/AstroContext";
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
      <div className="max-w-sm">
        {status === "loading" ? (
          <p className="text-lg">Calculating your chart</p>
        ) : status === "error" ? (
          <p className="text-madder-deep" role="alert">
            {error}
          </p>
        ) : (
          <>
            <h2 className="text-xl">Your chart appears here</h2>
            <p className="mt-2 font-serif text-ink-soft">
              Enter your birth details to see the places your chart favours.
            </p>
          </>
        )}
      </div>
    </div>
  );
}

export function App() {
  const { status } = useAstro();
  const [mobileView, setMobileView] = useState<"guide" | "chart">("guide");
  const ready = status === "ready";

  return (
    <div className="flex h-full flex-col md:flex-row">
      <div className="flex gap-1 border-b border-rule bg-sheet p-2 md:hidden" role="tablist" aria-label="View">
        {(["guide", "chart"] as const).map((view) => (
          <button
            key={view}
            role="tab"
            aria-selected={mobileView === view}
            className={`flex-1 rounded-md py-2 font-medium ${mobileView === view ? "bg-ink text-sheet" : ""}`}
            onClick={() => setMobileView(view)}
          >
            {view === "guide" ? "Guide" : "Chart"}
          </button>
        ))}
      </div>
      <aside
        className={`min-h-0 flex-1 border-rule bg-paper md:block md:w-1/2 md:flex-none md:border-r ${
          mobileView === "guide" ? "block" : "hidden"
        }`}
        aria-label="Guide"
      >
        <Guide />
      </aside>
      <main
        className={`min-h-0 flex-1 flex-col bg-paper md:flex md:w-1/2 md:flex-none ${
          mobileView === "chart" ? "flex" : "hidden"
        }`}
        aria-label="Chart"
      >
        {ready ? (
          <>
            <PanelNav />
            <div className="min-h-0 flex-1">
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
    </div>
  );
}
