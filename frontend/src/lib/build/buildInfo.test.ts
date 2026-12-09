// SPDX-License-Identifier: AGPL-3.0-only

import { describe, expect, it } from "vitest";

import { builtAt, formatBuild, shortCommit } from "./buildInfo";

describe("build information", () => {
  it("formats branch and short commit like 'dev · fcc2af7'", () => {
    expect(formatBuild({ branch: "dev", commit: "fcc2af7d5e0b4c3a2f1e0d9c8b7a6f5e4d3c2b1a" })).toBe("dev · fcc2af7");
    expect(formatBuild({ branch: "main" })).toBe("main");
    expect(formatBuild({ commit: "abcdef0123" })).toBe("abcdef0");
    expect(shortCommit("abcdef0123")).toBe("abcdef0");
  });

  it("has no label without build information (a local run)", () => {
    expect(formatBuild({})).toBeNull();
    expect(formatBuild({ branch: null, commit: null, builtAt: null })).toBeNull();
    expect(formatBuild({ branch: "", commit: "" })).toBeNull();
  });

  it("parses the build time and ignores malformed values", () => {
    expect(builtAt({ builtAt: "2026-10-23T16:55:00Z" })?.toISOString()).toBe("2026-10-23T16:55:00.000Z");
    expect(builtAt({ builtAt: "gestern" })).toBeNull();
    expect(builtAt({})).toBeNull();
  });
});
