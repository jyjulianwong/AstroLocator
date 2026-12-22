import {
  type ReactNode,
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { api } from "./api";
import { clearProfile, loadName, loadProfile, saveName, saveProfile } from "./storage";
import {
  type BirthInput,
  type ChartResponse,
  type Framework,
  OBJECTIVES,
  type Objective,
  type RankedCity,
} from "./types";

export type Status = "empty" | "loading" | "ready" | "error";

interface AstroState {
  profile: BirthInput | null;
  /** For personalisation only, so it is never part of the profile sent to the API. May be empty. */
  name: string;
  status: Status;
  error: string | null;
  chart: ChartResponse | null;
  /** Top cities per objective (best-fit mode). */
  top: Record<Objective, RankedCity[]> | null;
  framework: Framework | null;
  /** Calculates everything for these birth details; throws ApiError for the form to show. */
  submit: (birth: BirthInput, name: string) => Promise<void>;
  /** Forgets the profile in this browser. */
  clear: () => void;
}

const Context = createContext<AstroState | null>(null);

export function AstroProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<BirthInput | null>(null);
  const [name, setName] = useState(loadName);
  const [status, setStatus] = useState<Status>("empty");
  const [error, setError] = useState<string | null>(null);
  const [chart, setChart] = useState<ChartResponse | null>(null);
  const [top, setTop] = useState<Record<Objective, RankedCity[]> | null>(null);
  const [framework, setFramework] = useState<Framework | null>(null);
  const started = useRef(false);

  const calculate = useCallback(async (birth: BirthInput) => {
    const [chartResponse, ...rankings] = await Promise.all([
      api.chart(birth),
      ...OBJECTIVES.map((o) => api.recommend(birth, "best", [o], { limit: 12 })),
    ]);
    const next = {} as Record<Objective, RankedCity[]>;
    OBJECTIVES.forEach((o, i) => {
      next[o] = rankings[i].ranked ?? [];
    });
    setChart(chartResponse);
    setTop(next);
    setProfile(birth);
    setStatus("ready");
    setError(null);
  }, []);

  const submit = useCallback(
    async (birth: BirthInput, newName: string) => {
      setStatus("loading");
      try {
        await calculate(birth);
        saveProfile(birth);
        saveName(newName);
        setName(newName);
      } catch (e) {
        setStatus(profile ? "ready" : "empty");
        throw e;
      }
    },
    [calculate, profile],
  );

  const clear = useCallback(() => {
    clearProfile();
    setProfile(null);
    setName("");
    setChart(null);
    setTop(null);
    setStatus("empty");
    setError(null);
  }, []);

  // Restore the saved profile once, and load the framework (needed for line filtering).
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    api.framework().then(setFramework).catch(() => undefined);
    const saved = loadProfile();
    if (!saved) return;
    setStatus("loading");
    calculate(saved).catch((e: unknown) => {
      setProfile(saved);
      setStatus("error");
      setError(e instanceof Error ? e.message : "Couldn't load your chart.");
    });
  }, [calculate]);

  const value = useMemo(
    () => ({ profile, name, status, error, chart, top, framework, submit, clear }),
    [profile, name, status, error, chart, top, framework, submit, clear],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useAstro(): AstroState {
  const value = useContext(Context);
  if (!value) throw new Error("useAstro must be used inside AstroProvider");
  return value;
}
