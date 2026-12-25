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
  const finalTranscript = results
    .filter((result) => result.isFinal)
    .map((result) => result.transcript.trim())
    .filter(Boolean)
    .join(" ");
  const base = baseDraft.trim();
  return [base, finalTranscript].filter(Boolean).join(" ");
}
