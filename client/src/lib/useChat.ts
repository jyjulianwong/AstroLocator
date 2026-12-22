import { MessageProcessor, type SurfaceModel } from "@a2ui/web_core";
import { basicCatalog } from "@a2ui/web_core/catalogs/basic/v1";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAstro } from "./AstroContext";
import { ApiError, api } from "./api";
import { useLayout } from "./LayoutContext";
import { makeReportFile, saveFile } from "./reportFile";
import { turnstileToken } from "./turnstile";
import type { EvidenceItem } from "./types";

export type ChatEntry =
  | { type: "user"; text: string }
  | { type: "assistant"; text: string; evidence: EvidenceItem[]; grounded: boolean }
  | { type: "surface"; surfaceId: string }
  | { type: "report"; file: File; url: string; includesBirth: boolean }
  | { type: "error"; text: string };

const HISTORY_LIMIT = 16;

interface ActionLike {
  name?: string;
  context?: Record<string, unknown>;
}

/** The conversation with the assistant: transcript, A2UI surfaces, and what their buttons do. */
export function useChat() {
  const { profile, name, chart, top } = useAstro();
  const navigate = useNavigate();
  const { setMobileView } = useLayout();
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [busy, setBusy] = useState(false);
  const [surfaces, setSurfaces] = useState<Map<string, SurfaceModel<never>>>(new Map());
  const processor = useRef<MessageProcessor<never> | null>(null);
  const entriesRef = useRef(entries);
  entriesRef.current = entries;
  const sendRef = useRef<(text: string) => Promise<void>>(async () => undefined);

  // Card buttons: open things in the chart panel, or answer the assistant's question.
  const onAction = useCallback(
    (action: ActionLike) => {
      const context = action.context ?? {};
      const text = (key: string) => (context[key] === undefined ? "" : String(context[key]));
      if (action.name === "open_city") {
        navigate(
          text("city_id")
            ? `/city/${text("city_id")}`
            : `/place?lat=${text("lat")}&lon=${text("lon")}&name=${encodeURIComponent(text("name"))}`,
        );
        setMobileView("chart");
      } else if (action.name === "open_compare") {
        const params = new URLSearchParams();
        text("places")
          .split("|")
          .filter(Boolean)
          .forEach((token) => params.append("c", token));
        navigate(`/compare?${params.toString()}`);
        setMobileView("chart");
      } else if (action.name === "choose" && text("option")) {
        void sendRef.current(text("option"));
      }
    },
    [navigate, setMobileView],
  );
  const onActionRef = useRef(onAction);
  onActionRef.current = onAction;

  useEffect(() => {
    const proc = new MessageProcessor([basicCatalog], async (action) => {
      onActionRef.current(action as ActionLike);
    });
    processor.current = proc as MessageProcessor<never>;
    const sync = () =>
      setSurfaces(new Map(proc.model.surfacesMap as Map<string, SurfaceModel<never>>));
    const created = proc.onSurfaceCreated(sync);
    const deleted = proc.onSurfaceDeleted(sync);
    return () => {
      created.unsubscribe();
      deleted.unsubscribe();
      proc.dispose();
    };
  }, []);

  const send = useCallback(
    async (raw: string) => {
      const text = raw.trim();
      if (!text || !profile || busy) return;
      const history = entriesRef.current
        .filter((e): e is Extract<ChatEntry, { type: "user" | "assistant" }> =>
          e.type === "user" || e.type === "assistant")
        .slice(-HISTORY_LIMIT)
        .map((e) => ({ role: e.type, text: e.text.replace(/\s*\[\d{1,2}\]/g, "") }));
      setEntries((current) => [...current, { type: "user", text }]);
      setBusy(true);
      try {
        const token = await turnstileToken();
        const response = await api.chat(profile, text, history, token);
        const added: ChatEntry[] = [
          {
            type: "assistant",
            text: response.reply,
            evidence: response.evidence,
            grounded: response.grounded,
          },
        ];
        if (response.a2ui.length > 0) {
          processor.current?.processMessages(response.a2ui as never);
          for (const message of response.a2ui) {
            const created = (message as { createSurface?: { surfaceId: string } }).createSurface;
            if (created) added.push({ type: "surface", surfaceId: created.surfaceId });
          }
        }
        setEntries((current) => [...current, ...added]);
        if (response.download && chart && top) {
          // The reply is already on screen; the file follows when it has been drawn.
          const includesBirth = response.download.include_birth_details;
          try {
            const file = await makeReportFile(top, profile, chart, includesBirth, name);
            const url = URL.createObjectURL(file);
            saveFile(url, file.name);
            setEntries((current) => [...current, { type: "report", file, url, includesBirth }]);
          } catch {
            setEntries((current) => [
              ...current,
              { type: "error", text: "Couldn't make the PDF. Ask me again." },
            ]);
          }
        }
      } catch (e) {
        const message =
          e instanceof ApiError || e instanceof Error ? e.message : "Something went wrong. Try again.";
        setEntries((current) => [...current, { type: "error", text: message }]);
      } finally {
        setBusy(false);
      }
    },
    [profile, name, chart, top, busy],
  );
  sendRef.current = send;

  const reset = useCallback(() => setEntries([]), []);
  return { entries, busy, surfaces, send, reset };
}
