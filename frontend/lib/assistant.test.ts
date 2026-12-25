import assert from "node:assert/strict";
import { test } from "node:test";
import { postAssistantMessage } from "./api";

test("postAssistantMessage sends bounded conversation history through the authenticated API client", async () => {
  const originalFetch = globalThis.fetch;
  const calls: { url: string; init?: RequestInit }[] = [];
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    if (url.endsWith("/api/v1/auth/csrf")) {
      return new Response(JSON.stringify({ csrf_token: "test-csrf-token" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    return new Response(JSON.stringify({
      answer: "Your Safe to Spend is available from the verified summary.",
      provider: "test",
      model: "test-model",
      tool_calls: [{ tool_name: "get_safe_to_spend", status: "success" }],
      read_only: true,
      turns: 2,
    }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  }) as typeof fetch;

  try {
    const history = Array.from({ length: 14 }, (_, index) => ({
      role: index % 2 === 0 ? "user" as const : "assistant" as const,
      content: `turn-${index}`,
    }));
    const response = await postAssistantMessage("How much can I spend?", history);
    const request = calls.find((call) => call.url.endsWith("/api/v1/assistant/message"));

    assert.ok(request);
    assert.equal(request.init?.method, "POST");
    assert.equal(request.init?.credentials, "include");
    assert.equal((request.init?.headers as Record<string, string>)["X-CSRF-Token"], "test-csrf-token");
    const body = JSON.parse(String(request.init?.body)) as { message: string; history: { content: string }[] };
    assert.equal(body.message, "How much can I spend?");
    assert.equal(body.history.length, 12);
    assert.equal(body.history[0].content, "turn-2");
    assert.equal(body.history[11].content, "turn-13");
    assert.equal(response.read_only, true);
    assert.equal(response.tool_calls[0].tool_name, "get_safe_to_spend");
  } finally {
    globalThis.fetch = originalFetch;
  }
});



test("assistant verification failures are not described as service outages", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    if (String(input).endsWith("/api/v1/auth/csrf")) {
      return new Response(JSON.stringify({ csrf_token: "test-csrf-token" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    return new Response(JSON.stringify({ detail: "The assistant response could not be verified." }), {
      status: 502,
      headers: { "content-type": "application/json" },
    });
  }) as typeof fetch;

  try {
    await assert.rejects(
      postAssistantMessage("What are my commitments?"),
      /couldn't safely verify/i,
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
