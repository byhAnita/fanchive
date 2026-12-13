// The fact-check page (DESIGN 10.1, 3-4 details), through the app's real routes
// with a faked fetch. The canary key must reach the Authorization header and
// nothing else: no URL, no body, no rendered text, no console call.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ProviderOut, VerifyResponse } from "../api/agent";
import en from "../i18n/en.json";
import zh from "../i18n/zh.json";
import { format } from "../i18n/messages";
import { SOURCES } from "../test/fixtures";
import { renderRoute } from "../test/render";
import { GLYPHS } from "../ui/Glyph";
import { forgetAllKeysInMemory, storageKey } from "./keyStore";
import { clearUsage, keepCheck } from "./session";

const CANARY = "sk-CANARY-7f3a9c";
const ID1 = "00000000-0000-0000-0000-0000000000a1";
const ID2 = "00000000-0000-0000-0000-0000000000a2";

const PROVIDERS: ProviderOut[] = [
  {
    name: "deepseek",
    display_name: "DeepSeek",
    prices_read: "2026-12-12",
    key_url: "https://platform.example.com/api_keys",
    peak_multiplier: 1,
    models: [
      {
        id: "deepseek-flash",
        default: true,
        input_per_million: 0.15,
        cached_input_per_million: 0.003,
        output_per_million: 0.6,
      },
      {
        id: "deepseek-v4-pro",
        default: false,
        input_per_million: 0.66,
        cached_input_per_million: 0.022,
        output_per_million: 1.98,
      },
    ],
  },
];

function answer(overrides: Partial<VerifyResponse> = {}): VerifyResponse {
  return {
    verdict: "supported",
    reason: "The 2008 post says so.",
    downgraded: false,
    quotes: [
      {
        document_id: ID1,
        published_at: "2008-10-07T12:38:00Z",
        source_key: "blog",
        role: "idol",
        text: "quoted words",
      },
    ],
    dropped_quotes: 0,
    attempts: 1,
    context: "retrieved",
    given: 2,
    retrieved: [
      { document_id: ID1, published_at: "2008-10-07T12:38:00Z", source_key: "blog", title: null, preview: "preview one" },
      { document_id: ID2, published_at: "2019-01-02T01:00:00Z", source_key: "mirror", title: "T2", preview: "preview two" },
    ],
    usage: {
      provider: "deepseek",
      model: "deepseek-flash",
      reported_model: "deepseek-flash-served",
      system_fingerprint: "fp",
      finish_reason: "stop",
      input_tokens: 1000,
      cached_input_tokens: 128,
      output_tokens: 70,
      latency_ms: 999,
      retrieval_ms: 39,
      total_ms: 1069,
      cost_usd: 0.000168,
    },
    ...overrides,
  };
}

interface Call {
  url: string;
  init: RequestInit | undefined;
}

type Reply = [number, unknown] | (() => Promise<Response>);

function stub(verify: Reply, providers: Reply = [200, PROVIDERS]): Call[] {
  const calls: Call[] = [];
  const reply = (r: Reply) =>
    typeof r === "function" ? r() : Promise.resolve(new Response(JSON.stringify(r[1]), { status: r[0] }));
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = input instanceof Request ? input.url : input instanceof URL ? input.href : input;
      calls.push({ url, init });
      const path = new URL(url, "http://test").pathname;
      if (path === "/api/agent/providers") return reply(providers);
      if (path === "/api/agent/verify") return reply(verify);
      if (path === "/api/sources") return reply([200, SOURCES]);
      return Promise.resolve(new Response("{}", { status: 599 }));
    }),
  );
  return calls;
}

const CONSOLE = ["log", "info", "warn", "error", "debug"] as const;
let spies: { mock: { calls: unknown[][] } }[] = [];

beforeEach(() => {
  forgetAllKeysInMemory();
  keepCheck(null);
  clearUsage();
  spies = CONSOLE.map((name) => vi.spyOn(console, name));
});

afterEach(() => {
  for (const spy of spies) {
    for (const args of spy.mock.calls) {
      expect(JSON.stringify(args.map(String))).not.toContain(CANARY);
    }
  }
  vi.restoreAllMocks();
});

const KEY_LABEL = format(zh["check.key.label"], { provider: "DeepSeek" });

async function openForm() {
  const view = renderRoute("/check");
  const claim = await screen.findByLabelText(zh["check.claim.label"]);
  const submit = screen.getByRole("button", { name: zh["check.submit"] });
  return { ...view, claim, submit };
}

/** The status row's button: "add key" without a usable key, "settings" with one. */
function opener() {
  return screen.getByRole("button", { name: new RegExp(`^(${zh["check.status.fill"]}|${zh["check.status.open"]})$`) });
}

function openPanel() {
  fireEvent.click(opener());
  const panel = screen.getByRole("dialog", { name: zh["check.panel.title"] });
  return { panel, key: within(panel).getByLabelText<HTMLInputElement>(KEY_LABEL) };
}

function closePanel() {
  fireEvent.click(screen.getByRole("button", { name: zh["check.panel.done"] }));
  expect(screen.queryByRole("dialog")).toBeNull();
}

async function check(claimText = "a claim", keyText = CANARY) {
  const form = await openForm();
  fireEvent.change(form.claim, { target: { value: claimText } });
  const { key } = openPanel();
  fireEvent.change(key, { target: { value: keyText } });
  closePanel();
  fireEvent.click(form.submit);
  return form;
}

function verifyCalls(calls: Call[]) {
  return calls.filter((c) => c.url.endsWith("/api/agent/verify"));
}

function expectNoCanaryOutsideTheHeader(calls: Call[]) {
  expect(document.body.textContent).not.toContain(CANARY);
  expect(document.title).not.toContain(CANARY);
  for (const call of calls) {
    expect(call.url).not.toContain(CANARY);
    expect(typeof call.init?.body === "string" ? call.init.body : "").not.toContain(CANARY);
  }
}

describe("check form", () => {
  it("shows only the task on the page: no key field, model or provider until the panel opens", async () => {
    stub([200, answer()]);
    await openForm();
    expect(screen.queryByLabelText(KEY_LABEL)).toBeNull();
    expect(screen.queryByRole("radio")).toBeNull();
    screen.getByText(format(zh["check.status.none"], { provider: "DeepSeek" }));
    expect(opener().textContent).toBe(zh["check.status.fill"]);
  });

  it("shows the one provider as text in the panel, its models from the server, and the price ratio", async () => {
    stub([200, answer()]);
    await openForm();
    const { panel } = openPanel();
    within(panel).getByText(format(zh["check.provider.line"], { provider: "DeepSeek" }));
    expect(within(panel).queryByRole("combobox")).toBeNull();
    const flash = within(panel).getByRole<HTMLInputElement>("radio", { name: /deepseek-flash/ });
    expect(flash.checked).toBe(true);
    expect(flash.closest("fieldset")!.querySelector("p")).toBeNull(); // no ratio for the default
    fireEvent.click(within(panel).getByRole("radio", { name: /deepseek-v4-pro/ }));
    within(panel).getByText(
      format(zh["check.model.ratio"], { model: "deepseek-v4-pro", base: "deepseek-flash", n: 4 }),
    );
  });

  it("offers a picker once there are two providers", async () => {
    const second = { ...PROVIDERS[0]!, name: "other", display_name: "Other" };
    stub([200, answer()], [200, [...PROVIDERS, second]]);
    await openForm();
    const { panel } = openPanel();
    const picker = within(panel).getByRole<HTMLSelectElement>("combobox");
    expect([...picker.options].map((o) => o.textContent)).toEqual(["DeepSeek", "Other"]);
  });

  it("enables the button only with a claim of 1-300 code points", async () => {
    stub([200, answer()]);
    const { claim, submit } = await openForm();
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(claim, { target: { value: "   " } });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(claim, { target: { value: "\u{1F350}".repeat(300) } });
    expect((submit as HTMLButtonElement).disabled).toBe(false);
    screen.getByText(format(zh["check.claim.count"], { n: 300, max: 300 }));
    fireEvent.change(claim, { target: { value: "x".repeat(301) } });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    expect(claim.getAttribute("aria-invalid")).toBe("true");
    screen.getByText(new RegExp(format(zh["check.claim.tooLong"], { max: 300 })));
  });

  it("opens the panel instead of sending when there is no key yet", async () => {
    const calls = stub([200, answer()]);
    const { claim, submit } = await openForm();
    fireEvent.change(claim, { target: { value: "ok" } });
    fireEvent.click(submit);
    const panel = screen.getByRole("dialog", { name: zh["check.panel.title"] });
    expect(document.activeElement).toBe(within(panel).getByLabelText(KEY_LABEL));
    expect(verifyCalls(calls)).toHaveLength(0);
  });

  it("keeps the key as a password field with a show/hide toggle", async () => {
    stub([200, answer()]);
    await openForm();
    const { panel, key } = openPanel();
    expect(key.getAttribute("type")).toBe("password");
    expect(key.getAttribute("autocomplete")).toBe("off");
    fireEvent.click(within(panel).getByRole("button", { name: zh["check.key.show"] }));
    expect(key.getAttribute("type")).toBe("text");
    fireEvent.click(within(panel).getByRole("button", { name: zh["check.key.hide"] }));
    expect(key.getAttribute("type")).toBe("password");
  });

  it("always shows where the claim and the key go, on the page and in the panel", async () => {
    stub([200, answer()]);
    await openForm();
    const line = format(zh["check.disclosure"], { provider: "DeepSeek" });
    screen.getByText(line);
    const { panel } = openPanel();
    within(panel).getByText(line);
  });
});

describe("the key panel", () => {
  it("guides to the provider's key page from the server's list, in a new tab", async () => {
    stub([200, answer()]);
    await openForm();
    const { panel } = openPanel();
    within(panel).getByRole("heading", { name: format(zh["check.guide.title"], { provider: "DeepSeek" }) });
    const link = within(panel).getByRole("link", { name: "platform.example.com/api_keys" });
    expect(link.getAttribute("href")).toBe("https://platform.example.com/api_keys");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(within(panel).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      `${format(zh["check.guide.step1"], { provider: "DeepSeek" })} platform.example.com/api_keys`,
      zh["check.guide.step2"],
      zh["check.guide.step3"],
      zh["check.guide.step4"],
      GLYPHS.warning + zh["check.tip.share"],
      GLYPHS.renew + format(zh["check.tip.lost"], { provider: "DeepSeek" }),
      GLYPHS.lock + zh["check.tip.kept"],
    ]);
  });

  it("links nothing when the key page is not http(s)", async () => {
    stub([200, answer()], [200, [{ ...PROVIDERS[0]!, key_url: "javascript:alert(1)" }]]);
    await openForm();
    const { panel } = openPanel();
    expect(within(panel).queryByRole("link")).toBeNull();
  });

  it("closes on Escape, on the backdrop and on Done, and gives the focus back", async () => {
    stub([200, answer()]);
    await openForm();
    const button = opener();
    openPanel();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(button);
    const { panel } = openPanel();
    fireEvent.click(panel); // inside: stays open
    screen.getByRole("dialog");
    fireEvent.click(panel.parentElement!);
    expect(screen.queryByRole("dialog")).toBeNull();
    openPanel();
    closePanel();
    expect(document.activeElement).toBe(button);
  });

  it("puts the focus on the close button when a key is already there", async () => {
    stub([200, answer()]);
    await openForm();
    const { key } = openPanel();
    fireEvent.change(key, { target: { value: CANARY } });
    closePanel();
    openPanel();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: zh["check.panel.close"] }));
  });

  it("shows the chosen model and that a key is set in the status row", async () => {
    stub([200, answer()]);
    await openForm();
    const { panel, key } = openPanel();
    fireEvent.change(key, { target: { value: CANARY } });
    fireEvent.click(within(panel).getByRole("radio", { name: /deepseek-v4-pro/ }));
    closePanel();
    screen.getByText(format(zh["check.status.ready"], { model: "deepseek-v4-pro" }));
    expect(opener().textContent).toBe(zh["check.status.open"]);
  });
});

describe("the key", () => {
  it("is not stored unless remembered; unticking deletes it; forgetting clears the field", async () => {
    stub([200, answer()]);
    await openForm();
    const { panel, key } = openPanel();
    fireEvent.change(key, { target: { value: CANARY } });
    expect(window.localStorage.getItem(storageKey("deepseek"))).toBeNull();
    const remember = within(panel).getByRole("checkbox", { name: zh["check.key.remember"] });
    fireEvent.click(remember);
    expect(window.localStorage.getItem(storageKey("deepseek"))).toBe(CANARY);
    fireEvent.click(remember);
    expect(window.localStorage.getItem(storageKey("deepseek"))).toBeNull();
    fireEvent.click(remember);
    fireEvent.click(within(panel).getByRole("button", { name: zh["check.key.forget"] }));
    expect(window.localStorage.getItem(storageKey("deepseek"))).toBeNull();
    expect(key.value).toBe("");
    expect((remember as HTMLInputElement).checked).toBe(false);
  });

  it("survives moving to another page in the tab", async () => {
    stub([200, answer()]);
    const { router } = await openForm();
    const { key } = openPanel();
    fireEvent.change(key, { target: { value: CANARY } });
    closePanel();
    await act(() => router.navigate("/about"));
    await act(() => router.navigate("/check"));
    await screen.findByText(format(zh["check.status.ready"], { model: "deepseek-flash" }));
    expect(openPanel().key.value).toBe(CANARY);
  });

  it("goes only into the Authorization header", async () => {
    const calls = stub([200, answer()]);
    await check("claim text");
    await screen.findByText(zh["check.verdict.supported"]);
    const [call] = verifyCalls(calls);
    expect(call!.init?.method).toBe("POST");
    expect(new Headers(call!.init?.headers).get("Authorization")).toBe(`Bearer ${CANARY}`);
    expect(JSON.parse(call!.init?.body as string)).toEqual({
      claim: "claim text",
      provider: "deepseek",
      model: "deepseek-flash",
      lang: "zh",
    });
    expectNoCanaryOutsideTheHeader(calls);
  });

  it("asks for the reason in the page's language, not the claim's", async () => {
    const calls = stub([200, answer()]);
    renderRoute("/check", "en");
    const claim = await screen.findByLabelText(en["check.claim.label"]);
    fireEvent.change(claim, { target: { value: "\u5979\u53bb\u8fc7\u5317\u4eac" } });
    fireEvent.click(screen.getByRole("button", { name: en["check.status.fill"] }));
    const panel = screen.getByRole("dialog", { name: en["check.panel.title"] });
    fireEvent.change(within(panel).getByLabelText(format(en["check.key.label"], { provider: "DeepSeek" })), {
      target: { value: CANARY },
    });
    fireEvent.click(screen.getByRole("button", { name: en["check.panel.done"] }));
    fireEvent.click(screen.getByRole("button", { name: en["check.submit"] }));
    await screen.findByText(en["check.verdict.supported"]);
    const [call] = verifyCalls(calls);
    expect(JSON.parse(call!.init?.body as string)).toMatchObject({ lang: "en" });
  });
});

describe("a running check", () => {
  it("disables the button with the seconds waited, and never retries by itself", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let release: (r: Response) => void = () => undefined;
    const calls = stub(() => new Promise<Response>((resolve) => (release = resolve)));
    const { submit } = await check();
    await waitFor(() => expect((submit as HTMLButtonElement).disabled).toBe(true));
    await act(() => vi.advanceTimersByTimeAsync(2000));
    expect(submit.textContent).toBe(format(zh["check.running"], { s: 2 }));
    await act(async () => {
      release(new Response(JSON.stringify({ detail: "x", type: "provider_error", attempts: 1 }), { status: 502 }));
      await Promise.resolve();
    });
    await screen.findByRole("alert");
    expect(verifyCalls(calls)).toHaveLength(1);
    expect(submit.textContent).toBe(zh["check.submit"]);
    vi.useRealTimers();
  });

  it("stops waiting when the page is left", async () => {
    const calls = stub(() => new Promise<Response>(() => undefined));
    const { router } = await check();
    await waitFor(() => expect(verifyCalls(calls)).toHaveLength(1));
    const signal = verifyCalls(calls)[0]!.init?.signal;
    expect(signal?.aborted).toBe(false);
    await act(() => router.navigate("/"));
    expect(signal?.aborted).toBe(true);
  });
});

describe("result", () => {
  it("shows the verdict with its fixed sub-line, the reason, linked quotes and the posts read", async () => {
    stub([200, answer()]);
    await check();
    const band = await screen.findByRole("heading", { name: zh["check.verdict.supported"] });
    expect(band).toBeDefined();
    screen.getByText(zh["check.verdict.note"]);
    screen.getByText("The 2008 post says so.");
    const quote = screen.getByText("quoted words").closest("a")!;
    expect(quote.getAttribute("href")).toBe(`/d/${ID1}`);
    expect(quote.textContent).toContain("2008-10-07");
    expect(quote.textContent).toContain("blog-zh");
    const read = screen.getByText(format(zh["check.retrieved"], { n: 2 })).closest("details")!;
    expect(read.open).toBe(false);
    const links = within(read).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([`/d/${ID1}`, `/d/${ID2}`]);
    expect(links[1]!.textContent).toContain("T2");
    expect(links[1]!.textContent).toContain("preview two");
    expect(links[1]!.textContent).toContain("2019-01-02");
  });

  it("with the whole archive, says how many posts were read instead of listing them", async () => {
    stub([200, answer({ context: "all", given: 325, retrieved: [] })]);
    await check();
    await screen.findByText(zh["check.verdict.note"]);
    screen.getByText(format(zh["check.readAll"], { n: 325 }));
    expect(document.querySelector("details")).toBeNull();
  });

  it("with retrieved posts, lists them and says nothing about the whole archive", async () => {
    stub([200, answer()]);
    await check();
    await screen.findByText(zh["check.verdict.note"]);
    expect(screen.queryByText(format(zh["check.readAll"], { n: 2 }))).toBeNull();
  });

  it("shows the usage line: served model, tokens, seconds, cost as an estimate", async () => {
    stub([200, answer()]);
    await check();
    await screen.findByText(zh["check.verdict.note"]);
    screen.getByText("deepseek-flash-served");
    screen.getByText(format(zh["check.usage.tokens"], { input: 1000, output: 70 }));
    screen.getByText(format(zh["check.usage.time"], { s: "1.1" }));
    screen.getByText(format(zh["check.usage.cost"], { cost: "$0.00017" }));
    expect(screen.queryByText(format(zh["check.usage.attempts"], { n: 1 }))).toBeNull();
  });

  it("shows an unknown cost and unknown tokens as a dash, and the calls when not 1", async () => {
    const base = answer();
    stub([
      200,
      answer({
        attempts: 2,
        usage: { ...base.usage, cost_usd: null, input_tokens: null, reported_model: null },
      }),
    ]);
    await check();
    await screen.findByText(zh["check.verdict.note"]);
    screen.getByText(format(zh["check.usage.costUnknown"], { cost: "—" }));
    screen.getByText(format(zh["check.usage.tokens"], { input: "—", output: 70 }));
    screen.getByText(format(zh["check.usage.attempts"], { n: 2 }));
    screen.getByText("deepseek-flash");
  });

  it("names a downgraded verdict and dropped quotes", async () => {
    stub([200, answer({ verdict: "not_enough_evidence", downgraded: true, dropped_quotes: 2, quotes: [] })]);
    await check();
    await screen.findByRole("heading", { name: zh["check.verdict.not_enough_evidence"] });
    screen.getByText(zh["check.downgraded"]);
    screen.getByText(format(zh["check.dropped"], { n: 2 }));
    expect(screen.queryByText(zh["check.quotes"])).toBeNull();
  });

  it("shows a contradicted verdict by its words, not only its colour", async () => {
    stub([200, answer({ verdict: "contradicted" })]);
    await check();
    await screen.findByRole("heading", { name: zh["check.verdict.contradicted"] });
  });

  it("is still there after opening a quoted post and coming back", async () => {
    stub([200, answer()]);
    const { router } = await check("kept claim");
    await screen.findByText("quoted words");
    await act(() => router.navigate(`/d/${ID1}`, { state: { from: "/check" } }));
    await act(() => router.navigate("/check"));
    await screen.findByText("quoted words");
    const claim = screen.getByLabelText<HTMLTextAreaElement>(zh["check.claim.label"]);
    expect(claim.value).toBe("kept claim");
  });
});

describe("errors", () => {
  const agentBody = (type: string, attempts: number) => ({ detail: `detail ${CANARY}?`, type, attempts });

  it("opens the panel on a refused key, with the message under the key field, without a billing note", async () => {
    const calls = stub([401, { detail: "x", type: "provider_auth", attempts: 1 }]);
    await check();
    const panel = await screen.findByRole("dialog", { name: zh["check.panel.title"] });
    const key = within(panel).getByLabelText(KEY_LABEL);
    const text = format(zh["check.error.keyRefused"], { provider: "DeepSeek" });
    const message = within(panel).getByText(new RegExp(text));
    expect(message.textContent).toBe(text);
    expect(key.getAttribute("aria-invalid")).toBe("true");
    expect(key.getAttribute("aria-describedby")).toBe(message.id);
    expect(document.activeElement).toBe(key);
    expect(screen.getAllByRole("alert")).toEqual([message]); // under the field only, no second card
    screen.getByText(format(zh["check.status.refused"], { provider: "DeepSeek" }));
    expectNoCanaryOutsideTheHeader(calls);
    fireEvent.change(key, { target: { value: "sk-new" } });
    expect(key.getAttribute("aria-invalid")).toBeNull();
    closePanel();
    screen.getByText(format(zh["check.status.ready"], { model: "deepseek-flash" }));
  });

  const cards: [number, string, keyof typeof zh, number][] = [
    [402, "provider_balance", "check.error.balance.title", 1],
    [429, "provider_rate_limited", "check.error.providerRateLimited.title", 1],
    [504, "provider_timeout", "check.error.timeout.title", 1],
    [502, "bad_model_output", "check.error.badOutput.title", 2],
    [502, "provider_error", "check.error.provider.title", 0],
  ];
  for (const [status, type, titleKey, attempts] of cards) {
    it(`shows ${type} as its own card, with the calls made`, async () => {
      const calls = stub([status, agentBody(type, attempts)]);
      await check();
      const alert = await screen.findByRole("alert");
      expect(alert.textContent).toContain(format(zh[titleKey], { provider: "DeepSeek" }));
      const note = format(zh["check.error.attempts"], { n: attempts });
      if (attempts > 0) {
        expect(alert.textContent).toContain(note);
      } else {
        expect(alert.textContent).not.toContain(zh["check.error.attempts"].slice(0, 4));
      }
      expect(within(alert).queryByRole("button")).toBeNull(); // no retry: each call costs
      expectNoCanaryOutsideTheHeader(calls);
    });
  }

  const ours: [number, unknown, keyof typeof zh][] = [
    [429, { detail: "x", type: "rate_limited" }, "check.error.rateLimited.title"],
    [503, { detail: "x", type: "agent_busy" }, "check.error.busy.title"],
    [503, { detail: "x", type: "agent_unavailable" }, "check.unavailable.title"],
    [422, { detail: [{ loc: ["body", "claim"], msg: "too long", type: "string_too_long" }] }, "check.error.claimLength.title"],
  ];
  for (const [status, body, titleKey] of ours) {
    it(`shows HTTP ${status} ${titleKey}`, async () => {
      stub([status, body]);
      await check();
      const alert = await screen.findByRole("alert");
      expect(alert.textContent).toContain(zh[titleKey]);
    });
  }

  it("shows an unanswered call as unreachable, with no browser text", async () => {
    const calls = stub(() => Promise.reject(new TypeError(`failed ${CANARY}`)));
    await check();
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(zh["error.unreachable.title"]);
    expectNoCanaryOutsideTheHeader(calls);
  });
});

describe("session usage in the panel", () => {
  /** The figure under a label in the usage block. */
  function figure(panel: HTMLElement, label: keyof typeof zh): string {
    const term = within(panel).getByText(zh[label], { selector: "dt" });
    return term.nextElementSibling?.textContent ?? "";
  }

  function usage(over: Partial<VerifyResponse["usage"]>): VerifyResponse {
    return answer({ usage: { ...answer().usage, ...over } });
  }

  /** Replies in turn, the last one repeated. */
  function replies(...list: Reply[]): Reply {
    let n = 0;
    return () => {
      const r = list[Math.min(n++, list.length - 1)];
      if (r === undefined) throw new Error("no reply given");
      return typeof r === "function"
        ? r()
        : Promise.resolve(new Response(JSON.stringify(r[1]), { status: r[0] }));
    };
  }

  function again(form: { claim: HTMLElement; submit: HTMLElement }, text: string) {
    fireEvent.change(form.claim, { target: { value: text } });
    fireEvent.click(form.submit);
  }

  it("shows dashes and no list before the first check", async () => {
    stub([200, answer()]);
    await openForm();
    const { panel } = openPanel();
    expect(within(panel).getByRole("heading", { name: zh["check.usage.title"] })).toBeTruthy();
    within(panel).getByText(zh["check.usage.empty"]);
    expect(figure(panel, "check.usage.checks")).toBe("0");
    for (const label of ["check.usage.average", "check.usage.cache", "check.usage.total"] as const) {
      expect(figure(panel, label)).toBe("\u2014");
    }
    expect(within(panel).queryByRole("list", { name: zh["check.usage.list"] })).toBeNull();
  });

  it("sums this tab's checks: count, average time, pooled cache rate, cost, newest first in a scrolling list", async () => {
    stub(
      replies(
        [200, usage({ reported_model: "first-model", total_ms: 1000, input_tokens: 1000, cached_input_tokens: 900, cost_usd: 0.0001 })],
        [200, usage({ reported_model: "second-model", total_ms: 3000, input_tokens: 3000, cached_input_tokens: 0, cost_usd: 0.0002 })],
      ),
    );
    const form = await check();
    await screen.findByText("first-model");
    again(form, "another claim");
    await screen.findByText("second-model");
    const { panel } = openPanel();
    expect(figure(panel, "check.usage.checks")).toBe("2");
    expect(figure(panel, "check.usage.average")).toBe(format(zh["check.usage.time"], { s: "2.0" }));
    expect(figure(panel, "check.usage.cache")).toBe("23%"); // 900 / 4000, not the mean of 90% and 0%
    expect(figure(panel, "check.usage.total")).toBe("$0.00030");
    expect(within(panel).queryByText(zh["check.usage.unknownCosts"].slice(0, 3), { exact: false })).toBeNull();
    const list = within(panel).getByRole("list", { name: zh["check.usage.list"] });
    expect(list.tabIndex).toBe(0);
    const rows = within(list).getAllByRole("listitem");
    expect(rows.map((r) => r.textContent?.includes("second-model"))).toEqual([true, false]);
    expect(rows[0]?.textContent).toContain(format(zh["check.usage.rowCache"], { p: "0%" }));
    expect(rows[1]?.textContent).toContain(format(zh["check.usage.rowCache"], { p: "90%" }));
    expect(rows[1]?.textContent).toContain("$0.00010");
    expect(rows[1]?.textContent).toMatch(/\d\d:\d\d:\d\d/);
  });

  it("lists a failed check that made calls, and a call with no answer, as unknown costs", async () => {
    stub(
      replies(
        [200, { ...usage({ cost_usd: 0.0001 }), attempts: 2 }],
        [502, { detail: "x", type: "bad_model_output", attempts: 2 }],
        () => Promise.reject(new TypeError("down")),
      ),
    );
    const form = await check();
    await screen.findByText("deepseek-flash-served");
    again(form, "second");
    await screen.findByRole("alert");
    again(form, "third");
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain(zh["error.unreachable.title"]));
    const { panel } = openPanel();
    expect(figure(panel, "check.usage.checks")).toBe(
      "3" + format(zh["check.usage.attempts"], { n: 4 }), // 2 + 2 calls known; the unanswered one unknown
    );
    expect(figure(panel, "check.usage.total")).toBe("$0.00010");
    within(panel).getByText(format(zh["check.usage.unknownCosts"], { n: 2 }));
    const rows = within(within(panel).getByRole("list", { name: zh["check.usage.list"] })).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(rows.filter((r) => r.textContent?.includes(zh["check.usage.failed"]))).toHaveLength(2);
  });

  it("does not list a refused key, an empty balance or our own rate limit: none is billed", async () => {
    stub(
      replies(
        [401, { detail: "x", type: "provider_auth", attempts: 1 }],
        [402, { detail: "x", type: "provider_balance", attempts: 1 }],
        [429, { detail: "x", type: "rate_limited" }],
      ),
    );
    const form = await check();
    await screen.findByRole("dialog");
    closePanel();
    again(form, "second");
    await screen.findByText(zh["check.error.balance.title"], { exact: false });
    again(form, "third");
    await screen.findByText(zh["check.error.rateLimited.title"], { exact: false });
    const { panel } = openPanel();
    expect(figure(panel, "check.usage.checks")).toBe("0");
    within(panel).getByText(zh["check.usage.empty"]);
  });

  it("keeps the usage when the page is left and opened again in the tab", async () => {
    stub([200, answer()]);
    const view = await check();
    await screen.findByText("deepseek-flash-served");
    view.unmount();
    await openForm();
    const { panel } = openPanel();
    expect(figure(panel, "check.usage.checks")).toBe("1");
  });
});

describe("before the form", () => {
  it("says the check is not open when the server has it off, and shows no form", async () => {
    stub([200, answer()], [503, { detail: "x", type: "agent_unavailable" }]);
    renderRoute("/check");
    await screen.findByText(zh["check.unavailable.title"]);
    expect(screen.queryByLabelText(zh["check.claim.label"])).toBeNull();
  });

  it("offers a retry when the provider list did not load", async () => {
    stub([200, answer()], [503, { detail: "x", type: "database_unavailable" }]);
    renderRoute("/check");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(zh["error.database.title"]);
    within(alert).getByRole("button", { name: zh["error.retry"] });
  });
});

describe("entries", () => {
  it("links Home and About to the check", async () => {
    stub([200, answer()]);
    const home = renderRoute("/");
    const card = await screen.findByRole("link", { name: new RegExp(zh["home.check"]) });
    expect(card.getAttribute("href")).toBe("/check");
    home.unmount();
    renderRoute("/about");
    await screen.findByRole("heading", { name: zh["about.check.title"] });
  });
});
