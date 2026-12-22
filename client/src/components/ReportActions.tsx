import { useState } from "react";
import { REPORT_FILE_NAME } from "../lib/reportFile";

/** Share and Download buttons for a PDF that has been made. */
export function ReportActions({ file, url }: { file: File; url: string }) {
  const [error, setError] = useState<string | null>(null);
  const canShare = navigator.canShare?.({ files: [file] });

  async function share() {
    try {
      await navigator.share({ files: [file], title: "My AstroLocator report" });
    } catch (e) {
      // Closing the share sheet is not a failure.
      if (!(e instanceof DOMException && e.name === "AbortError")) {
        setError("Sharing didn't work here. Download the PDF instead.");
      }
    }
  }

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {canShare && (
          <button type="button" className="btn-primary" onClick={() => void share()}>
            Share PDF
          </button>
        )}
        <a className={canShare ? "btn-quiet" : "btn-primary"} href={url} download={REPORT_FILE_NAME}>
          Download PDF
        </a>
      </div>
      {error && (
        <p className="mt-2 text-madder-deep" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
