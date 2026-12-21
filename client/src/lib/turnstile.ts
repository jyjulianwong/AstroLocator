// Optional Cloudflare Turnstile for the chat endpoint. Active only when
// VITE_TURNSTILE_SITE_KEY is set at build time; otherwise requests carry no token and the
// backend (with no secret configured) skips the check. Not yet exercised against live Cloudflare.

const SITE_KEY = import.meta.env.VITE_TURNSTILE_SITE_KEY as string | undefined;

interface TurnstileApi {
  render: (el: HTMLElement, options: Record<string, unknown>) => string;
  execute: (widgetId: string) => void;
  reset: (widgetId: string) => void;
}
declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

let widget: { id: string; pending: ((token: string) => void)[] } | null = null;

function loadScript(): Promise<void> {
  if (window.turnstile) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Couldn't load the verification check."));
    document.head.appendChild(script);
  });
}

/** A fresh single-use token, or undefined when Turnstile isn't configured. */
export async function turnstileToken(): Promise<string | undefined> {
  if (!SITE_KEY) return undefined;
  await loadScript();
  const api = window.turnstile;
  if (!api) throw new Error("Verification is unavailable. Reload the page.");
  return new Promise<string>((resolve, reject) => {
    if (!widget) {
      const host = document.createElement("div");
      host.style.display = "none";
      document.body.appendChild(host);
      const state: { id: string; pending: ((token: string) => void)[] } = { id: "", pending: [] };
      state.id = api.render(host, {
        sitekey: SITE_KEY,
        size: "invisible",
        execution: "execute",
        callback: (token: string) => {
          state.pending.splice(0).forEach((fn) => fn(token));
        },
        "error-callback": () => reject(new Error("Verification failed. Reload the page.")),
      });
      widget = state;
    }
    widget.pending.push((token) => {
      api.reset(widget?.id ?? "");
      resolve(token);
    });
    api.execute(widget.id);
  });
}
