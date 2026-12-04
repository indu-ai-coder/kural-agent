import { describe, expect, it } from "vitest";

import schema from "../../contracts/ws-protocol.schema.json";

import { RELAY_EVENT_TYPES, closeReason, parseRelayEvent } from "./protocol";

const CLIENT_TYPES = ["start", "text", "vad_end", "playback_started", "ui_decision", "stop"];

function schemaTypes(): string[] {
  return Object.keys((schema as { $defs: Record<string, unknown> }).$defs);
}

describe("protocol", () => {
  it("knows every relay → client message in the schema, and nothing else", () => {
    const relayTypes = schemaTypes().filter((t) => !CLIENT_TYPES.includes(t));
    expect([...RELAY_EVENT_TYPES].sort()).toEqual(relayTypes.sort());
  });

  it("parses known events and rejects junk", () => {
    expect(parseRelayEvent('{"type":"turn_complete","turn_id":3}')).toEqual({
      type: "turn_complete",
      turn_id: 3,
    });
    expect(parseRelayEvent('{"type":"mystery"}')).toBeNull();
    expect(parseRelayEvent("not json")).toBeNull();
    expect(parseRelayEvent("[1,2]")).toBeNull();
  });

  it("turns close codes into readable errors", () => {
    for (const code of [4401, 4408, 4429, 4500]) {
      expect(closeReason(code)).toContain(String(code));
    }
    expect(closeReason(4000)).toBe("Session ended.");
  });
});
