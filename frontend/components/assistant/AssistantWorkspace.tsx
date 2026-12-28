"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowUp,
  Check,
  ChevronDown,
  CircleHelp,
  Mic,
  MicOff,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Wallet,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { getAssistantTools, postAssistantMessage, type AssistantHistoryTurn, type AssistantToolTrace } from "@/lib/api";
import { cn } from "@/lib/utils";
import { composeVoiceDraft } from "@/lib/assistantVoice";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  toolCalls?: AssistantToolTrace[];

};

type SpeechRecognitionResultLike = {
  0: { transcript: string };
  isFinal: boolean;
};

type SpeechRecognitionLike = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: { resultIndex: number; results: ArrayLike<SpeechRecognitionResultLike> }) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

type SpeechWindow = Window & {
  SpeechRecognition?: new () => SpeechRecognitionLike;
  webkitSpeechRecognition?: new () => SpeechRecognitionLike;
};

const suggestedPrompts = [
  { icon: Wallet, label: "Safe to spend", prompt: "How much is safe to spend right now, and what affects it?" },
  { icon: Sparkles, label: "Financial overview", prompt: "Give me a concise overview of my household finances, including financial health and cash flow." },
  { icon: Wallet, label: "Cash-flow forecast", prompt: "Show my household cash-flow forecast for the next 90 days, including upcoming income, bills, obligations and projected Safe-to-Spend." },
  { icon: CircleHelp, label: "Upcoming obligations", prompt: "What obligations are coming up, and which need attention?" },
];

const toolLabels: Record<string, string> = {
  get_financial_summary: "Household financial summary",
  get_financial_intelligence: "Financial health and cash-flow intelligence",
  get_cash_flow_forecast: "Household cash-flow forecast",
  get_financial_health: "Household financial health assessment",
  simulate_safe_to_spend: "Safe-to-Spend simulation",
  get_safe_to_spend: "Safe to Spend",
  get_budgets: "Budgets",
  get_upcoming_obligations: "Upcoming obligations",
  get_savings_funds_and_goals: "Savings and goals",
  get_allocation_rules: "Allocation rules",
  preview_allocation: "Allocation preview",
  get_visible_accounts: "Visible accounts",
  get_valid_transaction_categories: "Transaction categories",
};

function makeId() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function toHistory(messages: ChatMessage[]): AssistantHistoryTurn[] {
  return messages.slice(-12).map(({ role, content }) => ({ role, content }));
}

export function AssistantWorkspace() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const sendingRef = useRef(false);
  const [error, setError] = useState<string | null>(null);
  const [failedRequest, setFailedRequest] = useState<{ message: string; history: AssistantHistoryTurn[] } | null>(null);
  const [listening, setListening] = useState(false);
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  const [toolsOpen, setToolsOpen] = useState<string | null>(null);
  const [availableTools, setAvailableTools] = useState<string[]>([]);
  const [showWelcome, setShowWelcome] = useState(true);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const voiceBaseDraftRef = useRef("");
  const voiceLatestDraftRef = useRef("");
  const voiceSessionActiveRef = useRef(false);
  const voiceRestartTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending, error]);

  useEffect(() => {
    return () => {
      voiceSessionActiveRef.current = false;
      if (voiceRestartTimerRef.current) clearTimeout(voiceRestartTimerRef.current);
      recognitionRef.current?.stop();
    };
  }, []);

  useEffect(() => {
    let active = true;
    getAssistantTools()
      .then((catalog) => { if (active) setAvailableTools(catalog.tools.map((tool) => tool.name)); })
      .catch(() => { /* The conversation endpoint remains authoritative if catalog metadata is unavailable. */ });
    return () => { active = false; };
  }, []);

  async function send(message: string, history = toHistory(messages), appendUser = true) {
    const clean = message.trim();
    if (!clean || sendingRef.current) return;
    setError(null);
    setVoiceNotice(null);
    setFailedRequest(null);
    setShowWelcome(false);
    if (appendUser) {
      setMessages((current) => [...current, { id: makeId(), role: "user", content: clean }]);
    }
    setDraft("");
    sendingRef.current = true;
    setSending(true);
    try {
      const response = await postAssistantMessage(clean, history);
      setMessages((current) => [
        ...current,
        {
          id: makeId(),
          role: "assistant",
          content: response.answer,
          toolCalls: response.tool_calls,

        },
      ]);
    } catch (requestError) {
      const messageText = requestError instanceof Error
        ? requestError.message
        : "The assistant couldn't complete that request.";
      setError(messageText);
      setFailedRequest({ message: clean, history });
    } finally {
      sendingRef.current = false;
      setSending(false);
      textareaRef.current?.focus();
    }
  }

  function startVoiceInput() {
    if (listening) {
      // Explicit Stop must prevent the browser from restarting dictation.
      voiceSessionActiveRef.current = false;
      if (voiceRestartTimerRef.current) clearTimeout(voiceRestartTimerRef.current);
      recognitionRef.current?.stop();
      setListening(false);
      setVoiceNotice("Dictation stopped. Review the complete transcript before sending.");
      return;
    }
    const speechWindow = window as SpeechWindow;
    const Recognition = speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition;
    if (!Recognition) {
      setVoiceNotice("Voice input isn't supported in this browser. You can still type your message.");
      return;
    }
    voiceBaseDraftRef.current = draft.trim();
    voiceLatestDraftRef.current = voiceBaseDraftRef.current;
    voiceSessionActiveRef.current = true;
    setVoiceNotice("Listening… speak naturally. Pause whenever you need; press the microphone again when you are finished.");
    const startRecognition = () => {
      if (!voiceSessionActiveRef.current) return;
      try {
        const recognition = new Recognition();
        recognition.lang = "en-NG";
        recognition.interimResults = true;
        recognition.continuous = true;
        recognition.onresult = (event) => {
          const nextDraft = composeVoiceDraft(voiceBaseDraftRef.current, Array.from(event.results).map((result) => ({
            isFinal: result.isFinal, transcript: result[0]?.transcript ?? "",
          })));
          voiceLatestDraftRef.current = nextDraft;
          if (nextDraft !== voiceBaseDraftRef.current) setDraft(nextDraft);
        };
        recognition.onerror = (event) => {
          const fatal = event.error === "not-allowed" || event.error === "service-not-allowed" || event.error === "audio-capture";
          if (fatal) {
            voiceSessionActiveRef.current = false;
            setListening(false);
            setVoiceNotice(event.error === "not-allowed" || event.error === "service-not-allowed"
              ? "Microphone permission was blocked. Allow microphone access in your browser settings."
              : "No microphone was detected. Check your microphone and try again.");
          } else {
            setVoiceNotice("Still listening. If a word was missed, continue speaking; you can edit the transcript before sending.");
          }
        };
        recognition.onend = () => {
          if (recognitionRef.current === recognition) recognitionRef.current = null;
          if (!voiceSessionActiveRef.current) { setListening(false); return; }
          // Carry the transcript forward before creating a new recognition
          // instance; each instance starts with an empty result list.
          voiceBaseDraftRef.current = voiceLatestDraftRef.current;
          // Some browsers end recognition after silence even in continuous mode.
          // Restarting keeps the user-controlled dictation session alive.
          voiceRestartTimerRef.current = setTimeout(() => {
            voiceRestartTimerRef.current = null;
            startRecognition();
          }, 300);
        };
        recognitionRef.current = recognition;
        recognition.start();
        setListening(true);
      } catch {
        voiceSessionActiveRef.current = false;
        setListening(false);
        setVoiceNotice("The microphone couldn't be started. Check browser permissions and try again.");
      }
    };
    startRecognition();
  }

  function clearConversation() {
    voiceSessionActiveRef.current = false;
    if (voiceRestartTimerRef.current) clearTimeout(voiceRestartTimerRef.current);
    recognitionRef.current?.stop();
    setMessages([]);
    setDraft("");
    setError(null);
    setFailedRequest(null);
    setVoiceNotice(null);
    setShowWelcome(true);
    setToolsOpen(null);
    textareaRef.current?.focus();
  }

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-6">
      <header className="flex flex-col gap-4 border-b border-line pb-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.16em] text-accent">
            <Sparkles className="h-3.5 w-3.5" aria-hidden />
            IPÌLẸ̀ Intelligence
          </div>
          <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-4xl">Ask IPÌLẸ̀</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Understand your household finances with answers grounded in the information you are permitted to see.
          </p>
        </div>
        <div className="flex items-center gap-2 self-start sm:self-auto">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1.5 text-xs text-muted">
            <ShieldCheck className="h-3.5 w-3.5 text-accent" aria-hidden />
            Read-only
          </span>
          <Button type="button" variant="outline" size="sm" onClick={clearConversation} disabled={sending || (!messages.length && !draft)}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden />
            New chat
          </Button>
        </div>
      </header>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_270px]">
        <section className="flex min-h-[620px] flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-soft" aria-label="Conversation">
          <div className="flex items-center justify-between border-b border-line px-5 py-4">
            <div className="flex items-center gap-3">
              <div className="grid h-10 w-10 place-items-center rounded-xl bg-subtle text-accent">
                <Sparkles className="h-5 w-5" aria-hidden />
              </div>
              <div>
                <p className="text-sm font-semibold text-ink">Financial assistant</p>
                <p className="text-xs text-muted">Money & Plan · Household-scoped</p>
              </div>
            </div>
            <span className="flex items-center gap-1.5 text-[11px] text-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-gold" />
              Session conversation
            </span>
          </div>

          <div className="flex-1 space-y-5 overflow-y-auto px-4 py-6 sm:px-6" aria-live="polite" aria-relevant="additions text">
            {showWelcome && messages.length === 0 ? (
              <div className="mx-auto flex max-w-xl flex-col items-center py-8 text-center">
                <div className="mb-5 grid h-14 w-14 place-items-center rounded-2xl bg-subtle text-accent">
                  <Sparkles className="h-7 w-7" aria-hidden />
                </div>
                <p className="text-xl font-semibold tracking-tight text-ink">Good questions lead to better decisions.</p>
                <p className="mt-2 max-w-md text-sm leading-6 text-muted">
                  Ask about your Safe to Spend, budgets, obligations, savings goals or allocation rules. I’ll use approved read-only financial tools and explain what the information supports.
                </p>
                <div className="mt-7 grid w-full gap-2 text-left sm:grid-cols-3">
                  {suggestedPrompts.map(({ icon: Icon, label, prompt }) => (
                    <button
                      key={label}
                      type="button"
                      onClick={() => void send(prompt)}
                      className="group rounded-xl border border-line bg-canvas p-3 text-left transition hover:border-accent/40 hover:bg-subtle/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                    >
                      <Icon className="mb-3 h-4 w-4 text-accent" aria-hidden />
                      <span className="block text-xs font-semibold text-ink">{label}</span>
                      <span className="mt-1 block text-[11px] leading-4 text-muted">Ask a question</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            {messages.map((message) => (
              <article key={message.id} className={cn("flex gap-3", message.role === "user" ? "justify-end" : "justify-start")}>
                {message.role === "assistant" ? (
                  <div className="mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-subtle text-accent">
                    <Sparkles className="h-4 w-4" aria-hidden />
                  </div>
                ) : null}
                <div className={cn(
                  "max-w-[88%] rounded-2xl px-4 py-3 sm:max-w-[82%]",
                  message.role === "user" ? "rounded-br-md bg-accent text-white" : "rounded-bl-md border border-line bg-canvas text-ink",
                )}>
                  <p className="whitespace-pre-wrap break-words text-sm leading-6">{message.content}</p>
                  {message.role === "assistant" ? (
                    <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line/70 pt-2 text-[10px] text-muted">
                      <span className="inline-flex items-center gap-1"><ShieldCheck className="h-3 w-3" aria-hidden /> Read-only response</span>
                      {message.toolCalls?.length ? (
                        <button
                          type="button"
                          onClick={() => setToolsOpen((current) => current === message.id ? null : message.id)}
                          className="inline-flex items-center gap-1 underline underline-offset-2"
                          aria-expanded={toolsOpen === message.id}
                        >
                          {message.toolCalls.length} tool call{message.toolCalls.length === 1 ? "" : "s"}
                          <ChevronDown className={cn("h-3 w-3 transition-transform", toolsOpen === message.id && "rotate-180")} aria-hidden />
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                  {message.role === "assistant" && toolsOpen === message.id && message.toolCalls?.length ? (
                    <ul className="mt-2 space-y-1 border-t border-line pt-2 text-[11px] text-muted">
                      {message.toolCalls.map((tool, index) => (
                        <li key={`${tool.tool_name}-${index}`} className="flex items-center gap-2">
                          {tool.status === "success" ? <Check className="h-3 w-3 text-accent" /> : <X className="h-3 w-3 text-muted" />}
                          {toolLabels[tool.tool_name] ?? tool.tool_name.replaceAll("_", " ")}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              </article>
            ))}

            {sending ? (
              <div className="flex items-start gap-3" role="status" aria-label="Assistant is thinking">
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-subtle text-accent">
                  <Sparkles className="h-4 w-4" aria-hidden />
                </div>
                <div className="rounded-2xl rounded-bl-md border border-line bg-canvas px-4 py-3">
                  <div className="flex items-center gap-2 text-xs text-muted">
                    <span className="flex gap-1"><i className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" /><i className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent [animation-delay:120ms]" /><i className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent [animation-delay:240ms]" /></span>
                    Checking approved financial information…
                  </div>
                </div>
              </div>
            ) : null}

            {error ? (
              <div className="rounded-xl border border-line bg-canvas p-4" role="alert">
                <div className="flex items-start gap-2">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-muted" aria-hidden />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-ink">I couldn’t complete that request.</p>
                    <p className="mt-1 text-xs leading-5 text-muted">{error}</p>
                    <p className="mt-1 text-xs leading-5 text-muted">No financial records were changed. You can retry when the service is available.</p>
                    {failedRequest ? (
                      <Button type="button" size="sm" variant="outline" className="mt-3" onClick={() => void send(failedRequest.message, failedRequest.history, false)} disabled={sending}>
                        <RotateCcw className="h-3 w-3" aria-hidden /> Retry
                      </Button>
                    ) : null}
                  </div>
                </div>
              </div>
            ) : null}
            <div ref={bottomRef} />
          </div>

          <form
            className="border-t border-line bg-surface p-3 sm:p-4"
            onSubmit={(event) => {
              event.preventDefault();
              void send(draft);
            }}
          >
            {voiceNotice ? (
              <div className="mb-2 flex items-center justify-between gap-3 rounded-lg bg-subtle px-3 py-2 text-xs text-muted" role="status">
                <span>{voiceNotice}</span>
                <button type="button" onClick={() => setVoiceNotice(null)} aria-label="Dismiss voice input message"><X className="h-3.5 w-3.5" /></button>
              </div>
            ) : null}
            <div className="flex items-end gap-2 rounded-xl border border-line bg-canvas p-2 focus-within:border-accent/50 focus-within:ring-2 focus-within:ring-accent/10">
              <textarea
                ref={textareaRef}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    void send(draft);
                  }
                }}
                placeholder="Ask about your household finances…"
                aria-label="Your message"
                rows={2}
                maxLength={4000}
                disabled={sending || listening}
                className="max-h-36 min-h-[52px] flex-1 resize-y bg-transparent px-2 py-2 text-sm leading-6 text-ink outline-none placeholder:text-muted/80 disabled:opacity-60"
              />
              <div className="flex items-center gap-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  onClick={startVoiceInput}
                  disabled={sending}
                  aria-label={listening ? "Stop voice input" : "Start voice input"}
                  title={listening ? "Stop voice input" : "Dictate a message"}
                  className={cn(listening && "text-accent")}
                >
                  {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                </Button>
                <Button type="submit" size="icon" disabled={!draft.trim() || sending} aria-label="Send message">
                  <ArrowUp className="h-4 w-4" aria-hidden />
                </Button>
              </div>
            </div>
            <div className="mt-2 flex items-center justify-between gap-3 px-1 text-[10px] text-muted">
              <span>Enter to send · Shift + Enter for a new line</span>
              <span>{draft.length}/4,000</span>
            </div>
            <p className="mt-2 px-1 text-[10px] leading-4 text-muted">
              Browser speech recognition may process audio under your browser provider’s privacy terms. Only the transcript is sent to IPÌLẸ̀ when you submit it.
            </p>
          </form>
        </section>

        <aside className="space-y-4">
          <section className="rounded-2xl border border-line bg-surface p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-ink">
              <ShieldCheck className="h-4 w-4 text-accent" aria-hidden />
              Built around your permissions
            </div>
            <p className="mt-2 text-xs leading-5 text-muted">
              The assistant uses your signed-in household context. Available information and tools depend on your existing role and access.
            </p>
            <ul className="mt-4 space-y-2.5 text-xs text-muted">
              <li className="flex gap-2"><Check className="h-3.5 w-3.5 shrink-0 text-accent" /> Read-only financial tools</li>
              <li className="flex gap-2"><Check className="h-3.5 w-3.5 shrink-0 text-accent" /> Verified figures from IPÌLẸ̀ services</li>
              <li className="flex gap-2"><Check className="h-3.5 w-3.5 shrink-0 text-accent" /> No transaction or allocation changes</li>
              <li className="flex gap-2"><Check className="h-3.5 w-3.5 shrink-0 text-accent" /> No direct access to your bank credentials</li>
            </ul>
            <div className="mt-4 border-t border-line pt-3">
              <p className="text-[11px] font-medium text-ink">
                {availableTools.length ? `${availableTools.length} tools available for this role` : "Role-based tools"}
              </p>
              {availableTools.length ? (
                <ul className="mt-2 space-y-1.5 text-[11px] text-muted">
                  {availableTools.slice(0, 6).map((name) => (
                    <li key={name} className="flex items-center gap-2">
                      <span className="h-1 w-1 rounded-full bg-accent" />
                      {toolLabels[name] ?? name.replaceAll("_", " ")}
                    </li>
                  ))}
                  {availableTools.length > 6 ? <li>+ {availableTools.length - 6} more</li> : null}
                </ul>
              ) : null}
            </div>
          </section>

          <section className="rounded-2xl border border-line bg-surface p-5">
            <p className="text-sm font-semibold text-ink">What you can ask</p>
            <div className="mt-3 space-y-3 text-xs leading-5 text-muted">
              <div><p className="font-medium text-ink">Money</p><p>Income, spending, budgets and Safe to Spend.</p></div>
              <div><p className="font-medium text-ink">Plan</p><p>Obligations, savings goals and existing allocation rules.</p></div>
              <div><p className="font-medium text-ink">Decisions</p><p>Ask for explanations or a read-only allocation preview.</p></div>
            </div>
          </section>

          <p className="px-1 text-[11px] leading-5 text-muted">
            Answers can only reflect information available to your account. Check important decisions against the relevant records in Money and Plan.
          </p>
        </aside>
      </div>
    </div>
  );
}
