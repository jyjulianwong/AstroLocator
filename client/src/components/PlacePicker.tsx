import { useEffect, useId, useState } from "react";
import { api } from "../lib/api";
import { useDebounced } from "../lib/useDebounced";

export interface PickedPlace {
  label: string;
  latitude: number;
  longitude: number;
  cityId?: string;
}

interface Props {
  /** "birthplace" searches every place; "city" suggests the reference cities first. */
  mode: "birthplace" | "city";
  label: string;
  placeholder?: string;
  initial?: string;
  onPick: (place: PickedPlace) => void;
  /** Clear the field after a pick (for "add another city" use). */
  clearOnPick?: boolean;
}

export function PlacePicker({ mode, label, placeholder, initial = "", onPick, clearOnPick }: Props) {
  const [text, setText] = useState(initial);
  const [options, setOptions] = useState<PickedPlace[]>([]);
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const query = useDebounced(text.trim(), 250);
  const listId = useId();

  useEffect(() => {
    if (!open || query.length < 2) {
      setOptions([]);
      setMessage(null);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const cities =
          mode === "city"
            ? (await api.cities(query, 6)).map<PickedPlace>((c) => ({
                label: `${c.name}, ${c.country_code}`,
                latitude: c.latitude,
                longitude: c.longitude,
                cityId: c.id,
              }))
            : [];
        const places =
          cities.length >= 3
            ? []
            : (await api.geocode(query)).map<PickedPlace>((p) => ({
                label: p.label,
                latitude: p.latitude,
                longitude: p.longitude,
              }));
        if (cancelled) return;
        const all = [...cities, ...places];
        setOptions(all);
        setMessage(all.length === 0 ? "No match. Try the city name with its country." : null);
      } catch (error) {
        if (!cancelled) {
          setOptions([]);
          setMessage(error instanceof Error ? error.message : "Search failed.");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [query, open, mode]);

  const pick = (place: PickedPlace) => {
    onPick(place);
    setText(clearOnPick ? "" : place.label);
    setOpen(false);
    setOptions([]);
  };

  return (
    <div className="relative">
      <label className="mb-1 block font-medium" htmlFor={`${listId}-input`}>
        {label}
      </label>
      <input
        id={`${listId}-input`}
        className="field"
        value={text}
        placeholder={placeholder}
        autoComplete="off"
        role="combobox"
        aria-expanded={open && options.length > 0}
        aria-controls={listId}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if (e.key === "Enter" && open && options[0]) {
            e.preventDefault();
            pick(options[0]);
          }
        }}
      />
      {open && (options.length > 0 || message) && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-md border border-rule bg-sheet shadow-md"
        >
          {options.map((option) => (
            <li key={`${option.label}-${option.latitude}`} role="option" aria-selected="false">
              <button
                type="button"
                className="block w-full px-3 py-2 text-left hover:bg-lagoon-wash"
                onClick={() => pick(option)}
              >
                {option.label}
              </button>
            </li>
          ))}
          {message && <li className="px-3 py-2 text-ink-soft">{message}</li>}
        </ul>
      )}
    </div>
  );
}
