import test from "node:test";
import assert from "node:assert/strict";
import { suggestEmail } from "../src/lib/emailSuggestion.ts";

test("corrects only known domain typos, retaining mailbox and plus tag",()=>{
  assert.equal(suggestEmail("  Sales+North@Gmial.COM "), "Sales+North@gmail.com");
  assert.equal(suggestEmail("ops@redifmail.com"),"ops@rediffmail.com");
  assert.equal(suggestEmail("ops@outlok.com"),"ops@outlook.com");
});
test("keeps business, QA, malformed and unfamiliar addresses unchanged",()=>{
  for (const email of ["team@msme.co.in","qa@example.com","s@gmial.com.biz","a@b@gmial.com",
    "@gmial.com","first last@outlok.com","a@constructor","owner@gmail.com"]) {
    assert.equal(suggestEmail(email),undefined);
  }
});
