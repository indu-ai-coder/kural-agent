// Placeholder entry point (T00). Audio core arrives in T14, auth in T15, UI panels in T16.

export const APP_NAME = "Kural";

/** Text shown until the real UI exists. */
export function placeholderMessage(relayUrl: string | undefined): string {
  return relayUrl
    ? `${APP_NAME}: web skeleton ready (relay: ${relayUrl})`
    : `${APP_NAME}: web skeleton ready (VITE_RELAY_WS_URL not set)`;
}

const root = typeof document !== "undefined" ? document.getElementById("app") : null;
if (root) {
  root.textContent = placeholderMessage(import.meta.env.VITE_RELAY_WS_URL as string | undefined);
}
