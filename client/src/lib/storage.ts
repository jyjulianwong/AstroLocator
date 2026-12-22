import type { BirthInput } from "./types";

// The only place birth details are kept: this browser. Nothing is stored server-side.
const KEY = "astrolocator.profile.v1";
// Kept apart from the birth details, which are sent to the API: the name never leaves the browser.
const NAME_KEY = "astrolocator.name.v1";

export function loadProfile(): BirthInput | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as BirthInput) : null;
  } catch {
    return null;
  }
}

export function saveProfile(profile: BirthInput): void {
  localStorage.setItem(KEY, JSON.stringify(profile));
}

export function clearProfile(): void {
  localStorage.removeItem(KEY);
  localStorage.removeItem(NAME_KEY);
}

export function loadName(): string {
  try {
    return localStorage.getItem(NAME_KEY) ?? "";
  } catch {
    return "";
  }
}

export function saveName(name: string): void {
  localStorage.setItem(NAME_KEY, name);
}
