import { A2uiSurface, MarkdownContext } from "@a2ui/react";
import { renderMarkdown } from "@a2ui/markdown-it";
import type { SurfaceModel } from "@a2ui/web_core";
import { useEffect, useRef, useState } from "react";
import type { ChatEntry } from "../lib/useChat";
import type { EvidenceItem } from "../lib/types";
import { Markdown } from "./Markdown";

function Evidence({ items, open, onToggle, highlight }: {
  items: EvidenceItem[];
  open: boolean;
  onToggle: (open: boolean) => void;
  highlight: number | null;
}) {
  if (items.length === 0) return null;
  return (
    <details
      className="mt-2 text-xs text-ink-soft"
      open={open}
      onToggle={(e) => onToggle((e.target as HTMLDetailsElement).open)}
    >
      <summary className="cursor-pointer font-medium">
        Where this comes from ({items.length})
      </summary>
      <ol className="mt-1 space-y-1">
        {items.map((item) => (
          <li
            key={item.id}
            className={`rounded px-2 py-1 ${highlight === item.n ? "bg-lagoon-wash" : ""}`}
          >
            <span className="tabular font-medium text-ink">{item.n}.</span> {item.label}
            {item.detail && <span className="font-serif">, traditionally linked to {item.detail}</span>}
          </li>
        ))}
      </ol>
    </details>
  );
}

function AssistantMessage({ entry }: { entry: Extract<ChatEntry, { type: "assistant" }> }) {
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState<number | null>(null);
  return (
    <div className="max-w-[40rem] rounded-lg rounded-tl-sm bg-sheet p-4" data-testid="assistant-message">
      <div className="prose-reading">
        <Markdown
          text={entry.text}
          onCite={(n) => {
            setOpen(true);
            setHighlight(n);
          }}
        />
      </div>
      {!entry.grounded && (
        <p className="mt-2 text-xs text-madder-deep">
          This answer couldn't be checked against your chart's calculations, so it has no figures.
        </p>
      )}
      <Evidence items={entry.evidence} open={open} onToggle={setOpen} highlight={highlight} />
    </div>
  );
}

interface Props {
  entries: ChatEntry[];
  surfaces: Map<string, SurfaceModel<never>>;
  busy: boolean;
}

export function ChatThread({ entries, surfaces, busy }: Props) {
  const end = useRef<HTMLDivElement>(null);
  // Keep the newest message, card or error in view.
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [entries.length, busy]);
  return (
    <div className="space-y-4" aria-live="polite" aria-label="Conversation">
      <MarkdownContext.Provider value={renderMarkdown}>
        {entries.map((entry, i) => {
          switch (entry.type) {
            case "user":
              return (
                <div key={i} className="flex justify-end">
                  <p className="max-w-[85%] rounded-lg rounded-tr-sm bg-ink px-4 py-2 text-sheet" data-testid="user-message">
                    {entry.text}
                  </p>
                </div>
              );
            case "assistant":
              return <AssistantMessage key={i} entry={entry} />;
            case "surface": {
              const surface = surfaces.get(entry.surfaceId);
              return surface ? (
                <div key={i} className="a2ui-card max-w-[40rem] rounded-lg border border-rule bg-sheet p-4" data-testid="a2ui-surface">
                  <A2uiSurface surface={surface} />
                </div>
              ) : null;
            }
            case "error":
              return (
                <p key={i} className="max-w-[40rem] rounded-md bg-madder-wash p-3 text-madder-deep" role="alert">
                  {entry.text}
                </p>
              );
          }
        })}
      </MarkdownContext.Provider>
      {busy && <p className="thinking text-ink-soft">Reading your chart</p>}
      <div ref={end} />
    </div>
  );
}
