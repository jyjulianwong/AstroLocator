import { buildReport } from "./report";
import type { BirthInput, ChartResponse, Objective, RankedCity } from "./types";

export const REPORT_FILE_NAME = "astrolocator-report.pdf";

export async function makeReportFile(
  top: Record<Objective, RankedCity[]>,
  profile: BirthInput,
  chart: ChartResponse,
  includeBirth: boolean,
  name: string,
): Promise<File> {
  // The PDF code is large, so it loads only when someone asks for a report.
  const { renderReportPdf } = await import("./reportPdf");
  const blob = await renderReportPdf(buildReport(top, profile, includeBirth, name), chart.geojson);
  return new File([blob], REPORT_FILE_NAME, { type: "application/pdf" });
}

/** Saves a file without waiting for a tap. Some phones block this, so keep a link on screen too. */
export function saveFile(url: string, name: string) {
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
}
