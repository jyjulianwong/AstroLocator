import { jsPDF } from "jspdf";
import { feature } from "topojson-client";
import land from "world-atlas/land-110m.json";
import { BODY_COLOURS, BODY_NAMES } from "./format";
import { type Report, reportSummary } from "./report";
import { BODIES, type GeoJsonCollection } from "./types";

// Pages are drawn on a canvas and placed in the PDF as images. The PDF's built-in fonts only
// cover Western European letters, and place names (Łódź, Đà Nẵng, a birthplace in any script)
// need more than that; the browser's fonts handle them all.

const WIDTH = 595; // A4 in points
const HEIGHT = 842;
const MARGIN = 40;
const INNER = WIDTH - MARGIN * 2;
const SCALE = 2.5; // about 180 dpi
const SITE = "https://astrolocator.jyjwong.com";

const INK = "#EEEBFF";
const SOFT = "#ABA8D0";
const GOLD = "#E9C97F";
const RULE = "#34366B";
const ROSE = "#FF9DC0";

const DISPLAY = '"Cormorant Garamond Variable", Georgia, serif';
const SANS = '"Bricolage Grotesque Variable", system-ui, sans-serif';
const SERIF = '"Source Serif 4 Variable", Georgia, serif';

const DASHES = { MC: [], IC: [1, 2.5], AC: [7, 3], DC: [3, 3] };

// The map shows latitudes 78°N to 58°S, where the cities are.
const MAP_RATIO = 136 / 360;
const FOOT = HEIGHT - MARGIN - 20; // where content has to stop

function wrap(ctx: CanvasRenderingContext2D, text: string, width: number): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of text.split(" ")) {
    const next = line ? `${line} ${word}` : word;
    if (line && ctx.measureText(next).width > width) {
      lines.push(line);
      line = word;
    } else {
      line = next;
    }
  }
  return line ? [...lines, line] : lines;
}

/** Longitudes carried past ±180 instead of jumping across the map. */
function unwrap(ring: number[][]): number[][] {
  let shift = 0;
  return ring.map(([lon, lat], i) => {
    if (i) {
      const step = lon - ring[i - 1][0];
      if (step > 180) shift -= 360;
      else if (step < -180) shift += 360;
    }
    return [lon + shift, lat];
  });
}

class Pages {
  readonly canvases: HTMLCanvasElement[] = [];
  ctx!: CanvasRenderingContext2D;
  y = 0;

  constructor() {
    this.add();
  }

  add() {
    const canvas = document.createElement("canvas");
    canvas.width = WIDTH * SCALE;
    canvas.height = HEIGHT * SCALE;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("This browser couldn't draw the report.");
    ctx.scale(SCALE, SCALE);
    ctx.textBaseline = "top";
    ctx.fillStyle = "#090A1C";
    ctx.fillRect(0, 0, WIDTH, HEIGHT);
    for (const [x, y, colour] of [
      [80, 60, "rgba(84,50,160,0.35)"],
      [520, 780, "rgba(20,100,120,0.3)"],
    ] as const) {
      const glow = ctx.createRadialGradient(x, y, 0, x, y, 360);
      glow.addColorStop(0, colour);
      glow.addColorStop(1, "rgba(9,10,28,0)");
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, WIDTH, HEIGHT);
    }
    // Scattered but repeatable stars.
    ctx.fillStyle = INK;
    for (let i = 1; i <= 110; i++) {
      ctx.globalAlpha = 0.15 + ((i * 7) % 10) / 30;
      ctx.fillRect((i * 0.618034 * WIDTH) % WIDTH, (i * 0.754877 * HEIGHT) % HEIGHT, 1.2, 1.2);
    }
    ctx.globalAlpha = 1;
    this.canvases.push(canvas);
    this.ctx = ctx;
    this.y = MARGIN;
  }

  text(text: string, font: string, colour: string, lineHeight: number, x = MARGIN, width = INNER) {
    this.ctx.font = font;
    this.ctx.fillStyle = colour;
    for (const line of wrap(this.ctx, text, width)) {
      this.ctx.fillText(line, x, this.y);
      this.y += lineHeight;
    }
  }
}

/** The app's name with the same "Alpha" tag as its header. */
function drawWordmark(pages: Pages) {
  const { ctx, y } = pages;
  ctx.font = `600 34px ${DISPLAY}`;
  const tagLeft = MARGIN + ctx.measureText("✦ AstroLocator").width + 8;
  pages.text("✦ AstroLocator", `600 34px ${DISPLAY}`, GOLD, 40);

  ctx.font = `600 9px ${SANS}`;
  const width = ctx.measureText("ALPHA").width + 14;
  ctx.beginPath();
  ctx.roundRect(tagLeft, y + 10, width, 16, 8);
  ctx.fillStyle = "rgba(157,140,255,0.3)";
  ctx.fill();
  ctx.strokeStyle = "#9D8CFF";
  ctx.lineWidth = 0.8;
  ctx.stroke();
  ctx.fillStyle = INK;
  ctx.fillText("ALPHA", tagLeft + 7, y + 13.5);
}

interface Marker {
  label: number;
  latitude: number;
  longitude: number;
}

const lineKeys = (goals: Report["goals"]) =>
  new Set(goals.flatMap((g) => g.places.flatMap((p) => p.lines.map((l) => `${l.body}:${l.angle}`))));

/** A world map, `width` wide and centred, with the named lines and numbered places. */
function drawMap(
  pages: Pages,
  geojson: GeoJsonCollection,
  named: Set<string>,
  markers: Marker[],
  width: number,
) {
  const { ctx } = pages;
  const top = pages.y;
  const left = MARGIN + (INNER - width) / 2;
  const height = width * MAP_RATIO;
  const x = (lon: number) => left + ((lon + 180) / 360) * width;
  const y = (lat: number) => top + ((78 - lat) / 136) * height;
  const path = (ring: number[][]) =>
    ring.forEach(([lon, lat], i) => ctx[i ? "lineTo" : "moveTo"](x(lon), y(lat)));

  ctx.save();
  ctx.beginPath();
  ctx.rect(left, top, width, height);
  ctx.clip();
  ctx.fillStyle = "#14163A";
  ctx.fillRect(left, top, width, height);

  const topology = land as unknown as Parameters<typeof feature>[0];
  const shapes = feature(topology, topology.objects.land) as unknown as {
    features: { geometry: { type: string; coordinates: number[][][] & number[][][][] } }[];
  };
  ctx.fillStyle = "#34406A";
  for (const { geometry } of shapes.features) {
    const polygons = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
    for (const polygon of polygons as number[][][][]) {
      // Drawn three times, a world apart, so shapes crossing the date line wrap round cleanly.
      for (const turn of [-360, 0, 360]) {
        ctx.beginPath();
        for (const ring of polygon) path(unwrap(ring).map(([lon, lat]) => [lon + turn, lat]));
        ctx.fill("evenodd");
      }
    }
  }

  // Only the lines the text talks about, so the map stays readable.
  ctx.lineWidth = 1.2;
  for (const { properties, geometry } of geojson.features) {
    if (!named.has(`${properties.body}:${properties.angle}`)) continue;
    ctx.strokeStyle = BODY_COLOURS[properties.body];
    ctx.setLineDash(DASHES[properties.angle]);
    for (const part of geometry.coordinates) {
      ctx.beginPath();
      path(part);
      ctx.stroke();
    }
  }
  ctx.setLineDash([]);

  ctx.font = `700 7px ${SANS}`;
  ctx.textAlign = "center";
  const placed: [number, number][] = [];
  for (const marker of markers) {
    let px = x(marker.longitude);
    const py = y(marker.latitude);
    // Neighbouring places sit side by side rather than on top of each other.
    while (placed.some(([qx, qy]) => Math.hypot(px - qx, py - qy) < 10)) px += 11;
    placed.push([px, py]);
    ctx.beginPath();
    ctx.arc(px, py, 5.5, 0, Math.PI * 2);
    ctx.fillStyle = GOLD;
    ctx.fill();
    ctx.fillStyle = "#090A1C";
    ctx.fillText(String(marker.label), px, py - 3.5);
  }
  ctx.textAlign = "left";
  ctx.restore();
  pages.y = top + height + 8;

  // Legend: planet colours, then what the line styles mean.
  ctx.font = `500 8px ${SANS}`;
  let lx = MARGIN;
  for (const body of BODIES) {
    if (![...named].some((key) => key.startsWith(`${body}:`))) continue;
    ctx.fillStyle = BODY_COLOURS[body];
    ctx.fillRect(lx, pages.y + 3, 10, 3);
    ctx.fillStyle = SOFT;
    ctx.fillText(BODY_NAMES[body], lx + 13, pages.y);
    lx += ctx.measureText(BODY_NAMES[body]).width + 25;
  }
  pages.y += 13;
  pages.text(
    "Solid: midheaven. Dotted: lower midheaven. Long dashes: rising. Short dashes: setting.",
    `400 8px ${SANS}`,
    SOFT,
    12,
  );
}

function divider(pages: Pages) {
  pages.ctx.fillStyle = RULE;
  pages.ctx.fillRect(MARGIN, pages.y, INNER, 0.6);
  pages.y += 8;
}

function drawPlaces(pages: Pages, goal: Report["goals"][number]) {
  for (const place of goal.places) {
    divider(pages);
    pages.text(`${place.rank}. ${place.name}`, `600 12px ${SANS}`, INK, 16);
    pages.text(reportSummary(place), `500 9px ${SANS}`, "#9BEDE6", 13);
    for (const line of place.lines) pages.text(line.text, `400 9.5px ${SERIF}`, INK, 13);
    if (!place.lines.length) {
      pages.text("No strong supportive lines nearby", `400 9.5px ${SERIF}`, SOFT, 13);
    }
    if (place.watch) pages.text(place.watch, `400 9.5px ${SERIF}`, ROSE, 13);
    pages.y += 5;
  }
}

function drawDisclaimer(pages: Pages) {
  pages.y += 6;
  divider(pages);
  pages.text(
    "Rankings compare places within one birth chart. They describe a traditional astrological reading that is not scientifically validated, and they don't predict how life will go anywhere. Planet positions: NASA JPL DE440s. Cities: GeoNames (CC BY 4.0). Coastlines: Natural Earth.",
    `400 8.5px ${SERIF}`,
    SOFT,
    12,
  );
}

/** How tall something comes out, found by drawing it on a page that is thrown away. */
function heightOf(draw: (scratch: Pages) => void): number {
  const scratch = new Pages();
  const start = scratch.y;
  draw(scratch);
  return scratch.y - start;
}

export async function renderReportPdf(report: Report, geojson: GeoJsonCollection): Promise<Blob> {
  // Web fonts load by character range, so ask for the ones this report's text needs.
  const sample = JSON.stringify(report);
  await Promise.all(
    [`600 20px ${DISPLAY}`, `500 12px ${SANS}`, `400 12px ${SERIF}`].map((font) =>
      document.fonts.load(font, sample),
    ),
  );

  const pages = new Pages();
  drawWordmark(pages);
  const heading = report.name ? `Where ${report.name}’s chart points` : "Where my chart points";
  pages.text(heading, `500 20px ${DISPLAY}`, INK, 28);
  if (report.birth) pages.text(report.birth, `400 10px ${SERIF}`, SOFT, 14);
  pages.y += 8;
  const firsts = report.goals.flatMap((goal, i) =>
    goal.places.slice(0, 1).map((p) => ({ ...p, label: i + 1 })),
  );
  drawMap(pages, geojson, lineKeys(report.goals), firsts, INNER);
  pages.y += 14;

  pages.text("At a glance", `600 18px ${DISPLAY}`, INK, 26);
  report.goals.forEach((goal, i) => {
    const place = goal.places[0];
    if (!place) return;
    pages.text(`${i + 1}  ${goal.title}: ${place.name}`, `600 12px ${SANS}`, INK, 16);
    pages.text(reportSummary(place), `400 10px ${SERIF}`, SOFT, 14, MARGIN + 14, INNER - 14);
    pages.y += 5;
  });

  // One page per goal, like the tabs in the app.
  report.goals.forEach((goal, i) => {
    const last = i === report.goals.length - 1;
    pages.add();
    pages.text(goal.title, `600 28px ${DISPLAY}`, GOLD, 34);
    pages.text(goal.blurb, `400 11px ${SERIF}`, SOFT, 20);

    // The map gives up height when the text below it runs long, so a goal never spills over.
    const below = heightOf((scratch) => {
      drawPlaces(scratch, goal);
      if (last) drawDisclaimer(scratch);
    });
    const legend = 40;
    const width = Math.min(INNER, (FOOT - pages.y - legend - below) / MAP_RATIO);
    const markers = goal.places.map((p) => ({ ...p, label: p.rank }));
    drawMap(pages, geojson, lineKeys([goal]), markers, width);
    pages.y += 6;
    drawPlaces(pages, goal);
    if (last) drawDisclaimer(pages);
  });
  if (!report.goals.length) drawDisclaimer(pages);

  const pdf = new jsPDF({ unit: "pt", format: "a4", compress: true });
  pdf.setProperties({ title: "AstroLocator report" });
  pages.canvases.forEach((canvas, i) => {
    const ctx = canvas.getContext("2d")!;
    ctx.font = `500 8px ${SANS}`;
    ctx.fillStyle = SOFT;
    ctx.fillText(`Find yours at ${SITE.replace("https://", "")}`, MARGIN, HEIGHT - 28);
    ctx.textAlign = "right";
    ctx.fillText(`${i + 1} / ${pages.canvases.length}`, WIDTH - MARGIN, HEIGHT - 28);
    if (i) pdf.addPage();
    pdf.addImage(canvas.toDataURL("image/jpeg", 0.92), "JPEG", 0, 0, WIDTH, HEIGHT);
    pdf.link(MARGIN, HEIGHT - 32, 180, 14, { url: SITE });
  });
  return pdf.output("blob");
}
