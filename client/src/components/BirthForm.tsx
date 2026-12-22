import { type FormEvent, useState } from "react";
import { ApiError } from "../lib/api";
import { WINDOW_OPTIONS, degreesForMinutes } from "../lib/format";
import type { BirthInput, UtcCandidate } from "../lib/types";
import { PlacePicker, type PickedPlace } from "./PlacePicker";

type Accuracy = "exact" | "approximate" | "unknown";

interface Props {
  initial?: BirthInput | null;
  initialName?: string;
  onSubmit: (birth: BirthInput, name: string) => Promise<void>;
}

function offsetLabel(seconds: number): string {
  const sign = seconds < 0 ? "-" : "+";
  const abs = Math.abs(seconds);
  const h = String(Math.floor(abs / 3600)).padStart(2, "0");
  const m = String(Math.floor((abs % 3600) / 60)).padStart(2, "0");
  return `UTC${sign}${h}:${m}`;
}

export function BirthForm({ initial, initialName, onSubmit }: Props) {
  const [name, setName] = useState(initialName ?? "");
  const [date, setDate] = useState(initial?.birth_date ?? "");
  const [time, setTime] = useState(initial?.birth_time.slice(0, 5) ?? "");
  const [place, setPlace] = useState<PickedPlace | null>(
    initial
      ? { label: initial.place_name, latitude: initial.latitude, longitude: initial.longitude }
      : null,
  );
  const [accuracy, setAccuracy] = useState<Accuracy>(
    initial?.time_accuracy === "approximate" ? "approximate" : "exact",
  );
  const [windowMinutes, setWindowMinutes] = useState(initial?.approx_window_minutes ?? 30);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<UtcCandidate[] | null>(null);

  const today = new Date().toISOString().slice(0, 10);
  const ready = date && time && place && accuracy !== "unknown";

  async function submit(fold: 0 | 1 | null) {
    if (!place || accuracy === "unknown") return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit({
        birth_date: date,
        birth_time: `${time}:00`,
        place_name: place.label,
        latitude: place.latitude,
        longitude: place.longitude,
        fold,
        time_accuracy: accuracy,
        approx_window_minutes: accuracy === "approximate" ? windowMinutes : null,
      }, name.trim());
      setCandidates(null);
    } catch (e) {
      if (e instanceof ApiError && e.code === "ambiguous_birth_time" && e.candidates) {
        setCandidates(e.candidates);
      } else {
        setCandidates(null);
        setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
      }
    } finally {
      setBusy(false);
    }
  }

  const handle = (event: FormEvent) => {
    event.preventDefault();
    void submit(null);
  };

  return (
    <form onSubmit={handle} className="space-y-4" aria-label="Birth details">
      <div>
        <label className="mb-1 block font-medium" htmlFor="name">
          Your name <span className="font-normal text-ink-soft">(optional)</span>
        </label>
        <input
          id="name"
          type="text"
          className="field"
          autoComplete="given-name"
          maxLength={40}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <p className="mt-1 text-xs text-ink-soft">Shown on your chart and PDF report.</p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="mb-1 block font-medium" htmlFor="birth-date">
            Date of birth
          </label>
          <input
            id="birth-date"
            type="date"
            className="field"
            required
            max={today}
            min="1850-01-01"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </div>
        <div>
          <label className="mb-1 block font-medium" htmlFor="birth-time">
            Time of birth
          </label>
          <input
            id="birth-time"
            type="time"
            className="field"
            required={accuracy !== "unknown"}
            value={time}
            onChange={(e) => setTime(e.target.value)}
          />
        </div>
      </div>
      <p className="-mt-2 text-xs text-ink-soft">
        Use the clock time where you were born. We work out the time zone and daylight saving for
        that date and place.
      </p>

      <PlacePicker
        mode="birthplace"
        label="Place of birth"
        placeholder="Start typing a town or city"
        initial={initial?.place_name}
        onPick={setPlace}
      />

      <fieldset>
        <legend className="mb-1 font-medium">How sure are you of the time?</legend>
        <div className="space-y-1">
          {(
            [
              ["exact", "I know it to the minute"],
              ["approximate", "I know it roughly"],
              ["unknown", "I don't know it"],
            ] as const
          ).map(([value, text]) => (
            <label key={value} className="flex items-center gap-2">
              <input
                type="radio"
                name="accuracy"
                checked={accuracy === value}
                onChange={() => setAccuracy(value)}
              />
              {text}
            </label>
          ))}
        </div>
        {accuracy === "approximate" && (
          <div className="mt-2">
            <label className="sr-only" htmlFor="window">
              How close is it?
            </label>
            <select
              id="window"
              className="field"
              value={windowMinutes}
              onChange={(e) => setWindowMinutes(Number(e.target.value))}
            >
              {WINDOW_OPTIONS.map((o) => (
                <option key={o.minutes} value={o.minutes}>
                  {o.label}
                </option>
              ))}
            </select>
            <p className="mt-2 text-xs text-ink-soft">
              Every 4 minutes of birth time moves the map by one degree of longitude. {windowMinutes}{" "}
              minutes is about {degreesForMinutes(windowMinutes).toFixed(1)} degrees, roughly{" "}
              {Math.round(degreesForMinutes(windowMinutes) * 111)} km at the equator. We'll show how
              stable your results are across that window.
            </p>
          </div>
        )}
        {accuracy === "unknown" && (
          <p className="mt-2 rounded-md bg-madder-wash p-3 text-madder-deep" role="status">
            Without a birth time the map can't be placed. The Earth turns 15 degrees every hour, so
            a wrong time moves every line by hundreds of kilometres. A birth certificate or hospital
            record usually has the time.
          </p>
        )}
      </fieldset>

      {candidates && (
        <div className="rounded-md border border-madder bg-madder-wash p-3" role="alert">
          <p className="font-medium text-madder-deep">That clock time happened twice</p>
          <p className="mt-1">The clocks went back that night. Which one was it?</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {candidates.map((c) => (
              <button
                key={c.fold}
                type="button"
                className="btn-quiet"
                disabled={busy}
                onClick={() => void submit(c.fold)}
              >
                {c.fold === 0 ? "The first time" : "The second time"} ({offsetLabel(c.utc_offset_seconds)})
              </button>
            ))}
          </div>
        </div>
      )}

      {error && (
        <p className="rounded-md bg-madder-wash p-3 text-madder-deep" role="alert">
          {error}
        </p>
      )}

      <button type="submit" className="btn-primary w-full" disabled={!ready || busy}>
        {busy ? "Calculating your chart" : "Show my chart"}
      </button>
      <p className="text-xs text-ink-soft">
        Your details stay in this browser. Your birth details are sent to the calculation service
        with each request and never stored or logged there. Your name is never sent.
      </p>
    </form>
  );
}
