import { reportRestriction } from "./restrictions";
import type {
  BirthInput,
  ChartResponse,
  ChatResponse,
  City,
  Framework,
  GeocodedPlace,
  Objective,
  PlaceAnalysis,
  RecommendResponse,
  StabilityReport,
  UtcCandidate,
} from "./types";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public candidates?: UtcCandidate[],
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(BASE + path, init);
  } catch {
    throw new ApiError(0, "network", "Can't reach the AstroLocator service. Check your connection and try again.");
  }
  if (!response.ok) {
    let detail: { code?: string; message?: string; candidates?: UtcCandidate[] } = {};
    try {
      const body = await response.json();
      detail = typeof body.detail === "object" && body.detail !== null ? body.detail : {};
      if (!detail.message && Array.isArray(body.detail)) {
        detail = { code: "invalid_request", message: "Some details look invalid. Check the form and try again." };
      }
    } catch {
      /* non-JSON error body */
    }
    reportRestriction(detail);
    // API Gateway answers 502/503/504 with a bare body when a Lambda is still starting or
    // runs past its 30 s limit; say so plainly instead of showing a status code.
    const busy = [502, 503, 504].includes(response.status);
    throw new ApiError(
      response.status,
      detail.code ?? (busy ? "busy" : "error"),
      detail.message ??
        (busy
          ? "The service is waking up or busy. Wait a few seconds and try again."
          : `The service returned an error (${response.status}).`),
      detail.candidates,
    );
  }
  return (await response.json()) as T;
}

const post = <T>(path: string, body: unknown): Promise<T> =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export type PlaceInput = { city_id: string } | { latitude: number; longitude: number; name?: string };

export const api = {
  chart: (birth: BirthInput) => post<ChartResponse>("/astrocartography/v1/chart", { birth }),
  recommend: (
    birth: BirthInput,
    mode: "best" | "custom" | "balanced" | "pareto",
    objectives: Objective[],
    options: { weights?: Record<string, number>; limit?: number } = {},
  ) => post<RecommendResponse>("/astrocartography/v1/recommend", { birth, mode, objectives, ...options }),
  analyse: (birth: BirthInput, place: PlaceInput) =>
    post<{ analysis: PlaceAnalysis }>("/astrocartography/v1/cities/analyse", { birth, place }).then((r) => r.analysis),
  compare: (birth: BirthInput, places: PlaceInput[]) =>
    post<{ analyses: PlaceAnalysis[] }>("/astrocartography/v1/compare", { birth, places }).then((r) => r.analyses),
  geocode: (query: string) =>
    post<{ places: GeocodedPlace[] }>("/astrocartography/v1/geocode", { query }).then((r) => r.places),
  cities: (q: string, limit = 8) =>
    request<{ cities: City[] }>(`/astrocartography/v1/cities?q=${encodeURIComponent(q)}&limit=${limit}`).then(
      (r) => r.cities,
    ),
  stability: (birth: BirthInput, objective: Objective, topN = 10) =>
    post<{ report: StabilityReport }>("/astrocartography/v1/stability", { birth, objective, top_n: topN }).then(
      (r) => r.report,
    ),
  chat: (
    birth: BirthInput,
    message: string,
    history: { role: "user" | "assistant"; text: string }[],
    turnstileToken?: string,
  ) =>
    post<ChatResponse>("/agent/v1/chat", {
      birth,
      message,
      history,
      ...(turnstileToken ? { turnstile_token: turnstileToken } : {}),
    }),
  framework: () => request<Framework>("/astrocartography/v1/framework"),
};
