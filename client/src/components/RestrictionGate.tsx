import type { ReactNode } from "react";
import { useRestriction } from "../lib/restrictions";
import { Orrery } from "./Orrery";

/** Shows the app, or the server's refusal in its place. The one screen for every restriction. */
export function RestrictionGate({ children }: { children: ReactNode }) {
  const restriction = useRestriction();
  if (!restriction) return children;
  return (
    <main className="relative z-10 flex h-full items-center justify-center overflow-y-auto p-6 text-center">
      <div className="rise glass max-w-md rounded-3xl p-8" role="alert">
        <Orrery fast={false} />
        <h1 className="mt-4 text-xl">{restriction.title}</h1>
        <p className="mt-3 font-serif text-base text-ink-soft">{restriction.message}</p>
      </div>
    </main>
  );
}
