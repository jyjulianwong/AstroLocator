import { useState } from "react";
import { useLocation } from "react-router-dom";
import { useAstro } from "../lib/AstroContext";
import { useLayout } from "../lib/LayoutContext";
import { api } from "../lib/api";
import { OBJECTIVE_NAMES, formatDate } from "../lib/format";
import type { StabilityReport } from "../lib/types";
import { useChat } from "../lib/useChat";
import { suggestionsFor } from "../lib/suggestions";
import { BirthForm } from "./BirthForm";
import { ChatThread } from "./ChatThread";
import { Composer } from "./Composer";
import { ReportExport } from "./ReportExport";

function Bubble({ children, label }: { children: React.ReactNode; label?: string }) {
  return (
    <section
      aria-label={label}
      className="glass rise max-w-[40rem] rounded-2xl rounded-tl-sm p-4"
    >
      {children}
    </section>
  );
}

function offset(seconds: number): string {
  const sign = seconds < 0 ? "-" : "+";
  const abs = Math.abs(seconds);
  return `UTC${sign}${String(Math.floor(abs / 3600)).padStart(2, "0")}:${String(Math.floor((abs % 3600) / 60)).padStart(2, "0")}`;
}

function StabilityCheck() {
  const { profile } = useAstro();
  const [report, setReport] = useState<StabilityReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    if (!profile) return;
    setBusy(true);
    setError(null);
    try {
      setReport(await api.stability(profile, "career", 10));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't run the check.");
    } finally {
      setBusy(false);
    }
  }

  const held = report
    ? report.cities.filter((c) => c.appearances >= Math.ceil(report.samples * 0.8)).length
    : 0;

  return (
    <div className="mt-3 border-t border-rule pt-3">
      <p className="font-medium">How much does the exact time matter?</p>
      {!report && (
        <button type="button" className="btn-quiet mt-2" disabled={busy} onClick={() => void run()}>
          {busy ? "Checking, this takes a few seconds" : "Check how stable these results are"}
        </button>
      )}
      {error && <p className="mt-2 text-madder-deep">{error}</p>}
      {report && (
        <div className="mt-1" data-testid="stability">
          <p>
            For {OBJECTIVE_NAMES[report.objective].toLowerCase()}, {held} of your top {report.top_n}{" "}
            places stayed in the top {report.top_n} across the whole {report.window_minutes}-minute
            window either side of your time.
          </p>
          {report.mean_overlap < 0.5 && (
            <p className="mt-1 text-madder-deep">
              That is a lot of movement: the results depend heavily on the exact minute. Treat
              individual places with caution, and look for regions that keep appearing.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export function Guide() {
  const { profile, name, status, error, chart, submit, clear } = useAstro();
  const [editing, setEditing] = useState(false);
  const chat = useChat();
  const location = useLocation();
  const { setMobileView } = useLayout();
  const canChat = status === "ready" && !editing;
  const showForm = status === "empty" || status === "loading" || editing || (status === "error" && editing);

  return (
    <div className="flex h-full flex-col">
      <header className="shrink-0 border-b border-rule px-4 py-3 sm:px-5 short:py-1">
        <div className="flex items-center gap-2">
          <h1 className="title-glow text-xl text-gold">
            <span aria-hidden="true">✦ </span>AstroLocator
          </h1>
          <span className="rounded-full border border-violet bg-violet/30 px-2 text-xs font-semibold uppercase tracking-wide">
            Alpha
          </span>
        </div>
        <p className="font-serif text-ink-soft [@media(max-height:600px)]:hidden">
          Find the places your birth chart favours, and see exactly why.
        </p>
      </header>

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4 sm:px-5 short:py-2" aria-live="polite">
        {!profile && (
          <Bubble label="Welcome">
            <p className="prose-reading">
              Tell me when and where you were born and I'll map where your chart points for career,
              love, home and personal growth. Everything shown comes from a calculation you can
              inspect; nothing is guessed.
            </p>
          </Bubble>
        )}

        {showForm && (
          <Bubble label="Your birth details">
            <BirthForm
              initial={profile}
              initialName={name}
              onSubmit={async (birth, newName) => {
                await submit(birth, newName);
                setEditing(false);
              }}
            />
          </Bubble>
        )}

        {status === "error" && !editing && (
          <Bubble label="Problem">
            <p className="text-madder-deep" role="alert">
              {error}
            </p>
            <button type="button" className="btn-quiet mt-2" onClick={() => setEditing(true)}>
              Edit my details
            </button>
          </Bubble>
        )}

        {profile && chart && status === "ready" && !editing && (
          <>
            <Bubble label="Your chart">
              <p className="font-medium">{name ? `${name}, your` : "Your"} chart is ready.</p>
              <p className="mt-1 font-serif">
                Born {formatDate(profile.birth_date)} at {profile.birth_time.slice(0, 5)} in{" "}
                {profile.place_name}.
              </p>
              <p className="tabular font-serif text-ink-soft">
                The clocks there ran at{" "}
                {chart.birth.timezone_source === "offset_override"
                  ? offset(chart.birth.utc_offset_seconds)
                  : `${offset(chart.birth.utc_offset_seconds)} (${chart.birth.timezone})`}
                , so the chart is set for {chart.birth.utc.slice(0, 16).replace("T", " ")} UTC.
              </p>
              {chart.birth.warnings.map((w) => (
                <p key={w.code} className="mt-2 rounded-md bg-madder-wash p-2 text-madder-deep" role="status">
                  {w.message}
                </p>
              ))}
              {profile.time_accuracy === "approximate" && <StabilityCheck />}
              <ReportExport />
              <button type="button" className="btn-primary mt-3 w-full split:hidden" onClick={() => setMobileView("chart")}>
                See my chart
              </button>
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className="btn-quiet" onClick={() => setEditing(true)}>
                  Edit details
                </button>
                <button
                  type="button"
                  className="btn-quiet"
                  onClick={() => {
                    if (window.confirm("Forget your birth details in this browser?")) clear();
                  }}
                >
                  Forget my details
                </button>
              </div>
            </Bubble>
            <Bubble label="Where to start">
              <p className="prose-reading">
                Your chart ranks places for each goal. Open any place to see which lines
                pass near it, how far away they are, and what each one traditionally means. Compare
                places side by side, or open the map to see the lines themselves.
              </p>
            </Bubble>
          </>
        )}

        {canChat && <ChatThread entries={chat.entries} surfaces={chat.surfaces} busy={chat.busy} />}
      </div>

      <footer className="shrink-0 space-y-2 border-t border-rule px-4 py-3 sm:px-5 short:py-1.5">
        {canChat && chat.entries.length === 0 && (
          <ul
            className="flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none] split:flex-wrap"
            data-scroll-x
            aria-label="Suggested questions"
          >
            {suggestionsFor(location.pathname).map((question) => (
              <li key={question} className="shrink-0 split:shrink">
                <button
                  type="button"
                  className="chip chip-off text-left"
                  onClick={() => void chat.send(question)}
                >
                  {question}
                </button>
              </li>
            ))}
          </ul>
        )}
        <Composer
          disabled={!canChat}
          busy={chat.busy}
          placeholder={canChat ? "Ask about your results" : "Enter your birth details to start"}
          onSend={(text) => void chat.send(text)}
        />
      </footer>
    </div>
  );
}
