import { useState } from "react";
import { useAstro } from "../lib/AstroContext";
import { buildReport } from "../lib/report";

const FILE_NAME = "astrolocator-report.pdf";

/**
 * Makes the PDF first and offers Share and Download after: phones only allow the share sheet
 * straight from a tap, which a tap that also had to build the file may no longer count as.
 */
export function ReportExport() {
  const { profile, chart, top } = useAstro();
  const [includeBirth, setIncludeBirth] = useState(false);
  const [made, setMade] = useState<{ file: File; url: string; source: unknown } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!profile || !chart || !top) return null;
  // A file made before the details changed is out of date.
  const ready = made?.source === chart ? made : null;
  const canShare = ready && navigator.canShare?.({ files: [ready.file] });

  function discard() {
    if (made) URL.revokeObjectURL(made.url);
    setMade(null);
  }

  async function create() {
    if (!profile || !chart || !top) return;
    discard();
    setBusy(true);
    setError(null);
    try {
      // The PDF code is large, so it loads only when someone asks for a report.
      const { renderReportPdf } = await import("../lib/reportPdf");
      const blob = await renderReportPdf(buildReport(top, profile, includeBirth), chart.geojson);
      const file = new File([blob], FILE_NAME, { type: "application/pdf" });
      setMade({ file, url: URL.createObjectURL(file), source: chart });
    } catch {
      setError("Couldn't make the PDF. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function share() {
    if (!ready) return;
    try {
      await navigator.share({ files: [ready.file], title: "My AstroLocator report" });
    } catch (e) {
      // Closing the share sheet is not a failure.
      if (!(e instanceof DOMException && e.name === "AbortError")) {
        setError("Sharing didn't work here. Download the PDF instead.");
      }
    }
  }

  return (
    <div className="mt-3 border-t border-rule pt-3">
      <p className="font-medium">Share your report</p>
      <label className="mt-1 flex items-center gap-2 py-1">
        <input
          type="checkbox"
          checked={includeBirth}
          disabled={busy}
          onChange={(e) => {
            setIncludeBirth(e.target.checked);
            discard();
          }}
        />
        Include my birth date, time and place
      </label>
      {!includeBirth && (
        <p className="text-xs text-ink-soft">
          They're left out as text. The map's lines still depend on the moment you were born.
        </p>
      )}
      {!ready ? (
        <button type="button" className="btn-quiet mt-2" disabled={busy} onClick={() => void create()}>
          {busy ? "Making your PDF" : "Create PDF report"}
        </button>
      ) : (
        <div className="rise mt-2 flex flex-wrap gap-2">
          {canShare && (
            <button type="button" className="btn-primary" onClick={() => void share()}>
              Share PDF
            </button>
          )}
          <a className={canShare ? "btn-quiet" : "btn-primary"} href={ready.url} download={FILE_NAME}>
            Download PDF
          </a>
        </div>
      )}
      {error && (
        <p className="mt-2 text-madder-deep" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
