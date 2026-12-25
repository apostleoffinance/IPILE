export type SpeechResult = {
  isFinal: boolean;
  transcript: string;
};

/**
 * SpeechRecognition may emit multiple result events containing an updated
 * result list. Compose from the current final results instead of appending
 * each event to the draft, which duplicates earlier recognition hypotheses.
 */
export function composeVoiceDraft(baseDraft: string, results: SpeechResult[]): string {
  // Keep finalized segments and the latest interim hypothesis visible while
  // dictation is active. The browser replaces interim hypotheses as recognition
  // improves; composing from the current result list avoids duplicate words.
  const transcript = results
    .map((result) => result.transcript.trim())
    .filter(Boolean)
    .join(" ");
  const base = baseDraft.trim();
  return [base, transcript].filter(Boolean).join(" ");
}
