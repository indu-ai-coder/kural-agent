import { describe, expect, it } from "vitest";

import { APP_NAME, placeholderMessage } from "./main";

describe("placeholderMessage", () => {
  it("mentions the relay URL when configured", () => {
    expect(placeholderMessage("wss://relay.test/ws")).toContain("wss://relay.test/ws");
  });

  it("says when the relay URL is missing", () => {
    expect(placeholderMessage(undefined)).toBe(
      `${APP_NAME}: web skeleton ready (VITE_RELAY_WS_URL not set)`,
    );
  });
});
