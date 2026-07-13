import assert from "node:assert/strict";
import test from "node:test";

import { requireEnv } from "./require_env.mjs";

test("returns a trimmed environment value", () => {
  assert.equal(requireEnv("STITCH_API_KEY", { STITCH_API_KEY: "  local-value  " }), "local-value");
});

test("rejects a missing environment value", () => {
  assert.throws(() => requireEnv("STITCH_API_KEY", {}), /STITCH_API_KEY is required/);
});

test("rejects a whitespace-only environment value", () => {
  assert.throws(() => requireEnv("STITCH_API_KEY", { STITCH_API_KEY: "   " }), /STITCH_API_KEY is required/);
});

