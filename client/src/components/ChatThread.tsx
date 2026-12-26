import { A2uiSurface, MarkdownContext } from "@a2ui/react";
import { renderMarkdown } from "@a2ui/markdown-it";
import type { SurfaceModel } from "@a2ui/web_core";
import { useEffect, useRef, useState } from "react";
import type { ChatEntry } from "../lib/useChat";
import type { EvidenceItem } from "../lib/types";
import { Markdown } from "./Markdown";
import { ReportActions } from "./ReportActions";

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

/** Left-aligned row: the avatar overlaps the bubble's bottom-left corner so it costs no width. */
export function AssistantRow({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <div className="pb-2 pl-3">
      <div className={`relative min-w-0 max-w-[calc(100%-1.5rem)] sm:max-w-[34rem] ${className}`}>
        {children}
        <span className="avatar-ai absolute -bottom-3 -left-3" aria-hidden="true">✦</span>
      </div>
    </div>
  );
}

function AssistantMessage({ entry }: { entry: Extract<ChatEntry, { type: "assistant" }> }) {
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState<number | null>(null);
  return (
    <AssistantRow>
    <div className="bubble-ai" data-testid="assistant-message">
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
    </AssistantRow>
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
    if (entries.length > 0) end.current?.scrollIntoView({ block: "end" });
  }, [entries.length, busy]);
  return (
    <div className="space-y-4" aria-live="polite" aria-label="Conversation">
      <MarkdownContext.Provider value={renderMarkdown}>
        {entries.map((entry, i) => {
          switch (entry.type) {
            case "user":
              return (
                <div key={i} className="flex justify-end pr-1">
                  <p className="bubble-user" data-testid="user-message">
                    {entry.text}
                  </p>
                </div>
              );
            case "assistant":
              return <AssistantMessage key={i} entry={entry} />;
            case "report":
              return (
                <AssistantRow key={i}>
                <div className="bubble-ai" data-testid="chat-report">
                  <p className="font-medium">Your PDF report</p>
                  <p className="mb-2 text-xs text-ink-soft">
                    {entry.includesBirth
                      ? "Includes your birth date, time and place."
                      : "Birth date, time and place are not written in it."}{" "}
                    If it didn't download, use the button.
                  </p>
                  <ReportActions file={entry.file} url={entry.url} />
                </div>
                </AssistantRow>
              );
            case "surface": {
              const surface = surfaces.get(entry.surfaceId);
              return surface ? (
                <AssistantRow key={i}>
                  <div className="a2ui-card bubble-ai overflow-x-auto" data-testid="a2ui-surface">
                    <A2uiSurface surface={surface} />
                  </div>
                </AssistantRow>
              ) : null;
            }
            case "error":
              return (
                <AssistantRow key={i}>
                  <p className="rounded-[1.25rem] rounded-bl-[0.3rem] bg-madder-wash p-3 text-madder-deep" role="alert">
                    {entry.text}
                  </p>
                </AssistantRow>
              );
          }
        })}
      </MarkdownContext.Provider>
      {busy && <p className="thinking text-ink-soft">Reading your chart</p>}
      <div ref={end} />
    </div>
  );
}
