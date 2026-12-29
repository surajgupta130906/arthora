import test from "node:test";
import assert from "node:assert/strict";
import { riskFailure } from "../src/lib/riskError.ts";

test("Risk errors distinguish server failures from setup and session problems", () => {
  assert.match(riskFailure(500), /HTTP 500/);
  assert.match(riskFailure(401), /Sign in/);
  assert.match(riskFailure(405), /version/);
  assert.match(riskFailure(503, undefined, "dependencies"), /libraries/);
  assert.match(riskFailure(503, undefined, "permissions"), /permission/);
  assert.match(riskFailure(undefined, "ECONNABORTED"), /timed out/);
  assert.match(riskFailure(undefined, "ERR_NETWORK"), /reach/);
  assert.doesNotMatch(riskFailure(500, undefined, "private SQL"), /private SQL/);
});
