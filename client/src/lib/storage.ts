import type { BirthInput } from "./types";

// The only place birth details are kept: this browser. Nothing is stored server-side.
const KEY = "astrolocator.profile.v1";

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
}
