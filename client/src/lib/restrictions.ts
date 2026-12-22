// Restrictions (region, blocked IP and so on) are decided and worded by the server, in
// src/astrolocator/servers/common/restrictions.py. This only remembers that one was received, so that
// RestrictionGate can replace the app with the error page. New rules need no change here.
import { useSyncExternalStore } from "react";

export interface Restriction {
  code: string;
  title: string;
  message: string;
}

let current: Restriction | null = null;
const listeners = new Set<() => void>();

/** Called by the API layer with the `detail` of every failed response. */
export function reportRestriction(detail: unknown): void {
  const found = detail as (Restriction & { restricted?: boolean }) | null | undefined;
  if (found?.restricted !== true || current) return;
  current = { code: found.code, title: found.title, message: found.message };
  listeners.forEach((listener) => listener());
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};

export const useRestriction = (): Restriction | null =>
  useSyncExternalStore(subscribe, () => current);
