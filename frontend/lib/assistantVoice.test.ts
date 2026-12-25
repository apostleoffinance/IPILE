import assert from "node:assert/strict";
import { test } from "node:test";
import { composeVoiceDraft } from "./assistantVoice";

test("latest complete recognition result replaces earlier hypotheses", () => {
  const first = composeVoiceDraft("", [
    { isFinal: true, transcript: "What is" },
  ]);
  const second = composeVoiceDraft("", [
    { isFinal: true, transcript: "What is the family" },
  ]);
  const third = composeVoiceDraft("", [
    { isFinal: true, transcript: "What is the family's current financial strength" },
  ]);

  assert.equal(first, "What is");
  assert.equal(second, "What is the family");
  assert.equal(third, "What is the family's current financial strength");
});

test("typed draft is preserved without repeating prior voice hypotheses", () => {
  assert.equal(
    composeVoiceDraft("Please explain", [
      { isFinal: true, transcript: "What is the family" },
    ]),
    "Please explain What is the family",
  );
});

test("interim recognition hypotheses are visible while dictation is active", () => {
  assert.equal(
    composeVoiceDraft("Existing draft", [
      { isFinal: false, transcript: "What is the family's" },
    ]),
    "Existing draft What is the family's",
  );
});

test("updated interim hypotheses replace earlier partial wording", () => {
  assert.equal(
    composeVoiceDraft("", [
      { isFinal: true, transcript: "What if I receive" },
      { isFinal: false, transcript: "another one million naira" },
    ]),
    "What if I receive another one million naira",
  );
});
