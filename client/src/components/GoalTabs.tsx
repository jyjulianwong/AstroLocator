import { OBJECTIVE_NAMES } from "../lib/format";
import { OBJECTIVES, type Objective } from "../lib/types";

interface Props {
  value: Objective;
  onChange: (objective: Objective) => void;
}

export function GoalTabs({ value, onChange }: Props) {
  return (
    <div role="tablist" aria-label="Life goal" className="flex flex-wrap gap-2">
      {OBJECTIVES.map((objective) => (
        <button
          key={objective}
          role="tab"
          type="button"
          aria-selected={value === objective}
          className={`rounded-full border px-4 py-1.5 font-medium ${
            value === objective
              ? "border-ink bg-ink text-sheet"
              : "border-rule bg-sheet text-ink hover:border-ink"
          }`}
          onClick={() => onChange(objective)}
        >
          {OBJECTIVE_NAMES[objective]}
        </button>
      ))}
    </div>
  );
}
