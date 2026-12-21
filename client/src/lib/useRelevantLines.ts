import { useMemo } from "react";
import { useAstro } from "./AstroContext";
import type { Objective } from "./types";

/** "sun:MC" keys of the lines the interpretation framework uses for a goal; null until loaded. */
export function useRelevantLines(goal: Objective): Set<string> | null {
  const { framework } = useAstro();
  return useMemo(
    () =>
      framework
        ? new Set(framework.rules.filter((r) => r.objective === goal).map((r) => `${r.body}:${r.angle}`))
        : null,
    [framework, goal],
  );
}
