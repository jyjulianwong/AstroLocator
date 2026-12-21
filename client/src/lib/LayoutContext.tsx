import { type ReactNode, createContext, useContext, useMemo, useState } from "react";

type View = "guide" | "chart";

interface Layout {
  mobileView: View;
  setMobileView: (view: View) => void;
}

const Context = createContext<Layout | null>(null);

/** Which half is showing on a narrow screen; the split layout on wide screens ignores it. */
export function LayoutProvider({ children }: { children: ReactNode }) {
  const [mobileView, setMobileView] = useState<View>("guide");
  const value = useMemo(() => ({ mobileView, setMobileView }), [mobileView]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useLayout(): Layout {
  const value = useContext(Context);
  if (!value) throw new Error("useLayout must be used inside LayoutProvider");
  return value;
}
