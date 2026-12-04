import { describe, expect, it } from "vitest";

describe("HOW_TO_TRY", () => {
  it("covers what Kural is, the mic, three samples, typing and fictional data", async () => {
    const { HOW_TO_TRY } = await import("./ui");
    expect(HOW_TO_TRY.what).toMatch(/field engineers/);
    expect(HOW_TO_TRY.mic).toMatch(/allow the microphone/i);
    expect(HOW_TO_TRY.mic).toMatch(/type/i);
    expect(HOW_TO_TRY.samples).toHaveLength(3);
    expect(HOW_TO_TRY.samples[0]).toContain("SVC-88107");
    expect(HOW_TO_TRY.fictional).toMatch(/fictional/);
  });
});
