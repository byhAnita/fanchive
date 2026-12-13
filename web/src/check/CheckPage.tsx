// The fact-check page, /check (DESIGN 10.1, 3-4 details). The visitor brings
// their own key; each check is one paid call, so nothing here retries on its own.
// Key and model live in the key panel; this page shows the task and a status row.
import { useCallback, useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { fetchProviders, postVerify } from "../api/agent";
import type { ModelOut, ProviderOut, VerifyResponse } from "../api/agent";
import { useSources } from "../api/client";
import { describeCheckError } from "../api/errors";
import { ApiError, NetworkError } from "../api/failures";
import type { CheckProblem, CheckProblemKind } from "../api/errors";
import { IS_STATIC } from "../api/mode";
import { useLoad } from "../api/useLoad";
import { useOnline } from "../api/useOnline";
import { useLang, useT } from "../display/DisplayContext";
import type { MessageKey, Params } from "../i18n/messages";
import { PACK } from "../pack";
import { Glyph } from "../ui/Glyph";
import ui from "../ui/controls.module.css";
import { CheckResult } from "./CheckResult";
import { CLAIM_MAX, codePoints } from "./cost";
import { KeyPanel } from "./KeyPanel";
import { forgetKey, loadKey, saveKey } from "./keyStore";
import { keepCheck, lastCheck, recordUsage, usageLog } from "./session";
import type { UsageEntry } from "./session";
import styles from "./Check.module.css";

/** Title and body of each problem shown as a card (key_refused sits under the key field). */
/** Calls the server says it made before failing: those may be billed. 0 when the body does not say. */
function failedCalls(error: unknown): number {
  if (!(error instanceof ApiError) || typeof error.body !== "object" || error.body === null) {
    return 0;
  }
  const attempts = (error.body as { attempts?: unknown }).attempts;
  return typeof attempts === "number" && attempts > 0 ? attempts : 0;
}

/** The usage entry for a failed check, or null when no call can have been made. */
function failureEntry(error: unknown, model: string): UsageEntry | null {
  const blank = { at: Date.now(), model, ok: false, totalMs: null, inputTokens: null, cachedTokens: null, costUsd: null };
  if (error instanceof NetworkError) {
    return { ...blank, calls: null }; // no answer: unknown whether the provider was called
  }
  const calls = failedCalls(error);
  return calls > 0 ? { ...blank, calls } : null;
}

const CARD: Record<Exclude<CheckProblemKind, "key_refused" | "unknown">, [MessageKey, MessageKey]> = {
  balance: ["check.error.balance.title", "check.error.balance.body"],
  rate_limited: ["check.error.rateLimited.title", "check.error.rateLimited.body"],
  provider_rate_limited: ["check.error.providerRateLimited.title", "check.error.providerRateLimited.body"],
  agent_busy: ["check.error.busy.title", "check.error.busy.body"],
  agent_unavailable: ["check.unavailable.title", "check.unavailable.body"],
  provider_timeout: ["check.error.timeout.title", "check.error.timeout.body"],
  bad_model_output: ["check.error.badOutput.title", "check.error.badOutput.body"],
  provider_error: ["check.error.provider.title", "check.error.provider.body"],
  claim_length: ["check.error.claimLength.title", "check.error.claimLength.body"],
  database: ["error.database.title", "error.database.body"],
  offline: ["error.offline.title", "check.error.offline.body"],
  unreachable: ["error.unreachable.title", "error.unreachable.body"],
};

function ProblemCard({
  problem,
  provider,
  onRetry,
}: {
  problem: CheckProblem;
  provider: string;
  onRetry?: () => void;
}) {
  const t = useT();
  const params: Params = { provider, max: CLAIM_MAX };
  let title: string;
  let body: string;
  if (problem.kind === "unknown" || problem.kind === "key_refused") {
    title = t("error.unknown.title");
    body =
      problem.status === null
        ? t("error.unknown.body")
        : t("error.unknown.status", { status: problem.status });
  } else {
    const [titleKey, bodyKey] = CARD[problem.kind];
    title = t(titleKey, params);
    body = t(bodyKey, params);
  }
  return (
    <div className={`${ui.card} ${styles.problem}`} role="alert">
      <p className={styles.problemTitle}>{title}</p>
      <p className={styles.problemBody}>{body}</p>
      {problem.attempts > 0 && (
        <p className={styles.problemBody}>{t("check.error.attempts", { n: problem.attempts })}</p>
      )}
      {onRetry && (
        <button type="button" className={ui.secondary} onClick={onRetry}>
          {t("error.retry")}
        </button>
      )}
    </div>
  );
}

function Notice({ title, body }: { title?: string; body: string }) {
  return (
    <div className={`${ui.card} ${styles.notice}`}>
      {title !== undefined && <p className={styles.problemTitle}>{title}</p>}
      <p>{body}</p>
    </div>
  );
}

export function CheckPage() {
  const t = useT();
  const lang = useLang();
  return (
    <section className={styles.page}>
      <h1>
        <Glyph name="check" />
        <span>{t("check.title")}</span>
      </h1>
      <p className={styles.intro}>{t("check.intro", { name: PACK.display_name[lang] })}</p>
      {IS_STATIC ? <Notice body={t("check.static")} /> : <WithProviders />}
    </section>
  );
}

function WithProviders() {
  const t = useT();
  const { state, retry } = useLoad(fetchProviders, "providers");
  const online = useOnline(retry);
  if (state.status === "loading") {
    return <p className={styles.muted}>{t("check.loading")}</p>;
  }
  if (state.status === "error") {
    const problem = describeCheckError(state.error, online);
    if (problem.kind === "agent_unavailable") {
      return <Notice title={t("check.unavailable.title")} body={t("check.unavailable.body")} />;
    }
    return <ProblemCard problem={problem} provider="" onRetry={retry} />;
  }
  if (state.data.length === 0) {
    return <Notice title={t("check.unavailable.title")} body={t("check.unavailable.body")} />;
  }
  return <CheckForm providers={state.data} />;
}

function defaultModel(provider: ProviderOut): ModelOut | undefined {
  return provider.models.find((m) => m.default) ?? provider.models[0];
}

function CheckForm({ providers }: { providers: ProviderOut[] }) {
  const t = useT();
  const lang = useLang();
  const sources = useSources();
  const ids = useId();
  const [providerName, setProviderName] = useState(providers[0]!.name);
  const provider = providers.find((p) => p.name === providerName) ?? providers[0]!;
  const fallback = defaultModel(provider);
  const [modelId, setModelId] = useState(fallback?.id ?? "");
  const model = provider.models.find((m) => m.id === modelId) ?? fallback;

  const [claim, setClaim] = useState(() => lastCheck()?.claim ?? "");
  const [key, setKey] = useState(() => loadKey(providerName).key);
  const [remembered, setRemembered] = useState(() => loadKey(providerName).remembered);
  const [panelOpen, setPanelOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [result, setResult] = useState<VerifyResponse | null>(() => lastCheck()?.result ?? null);
  const [problem, setProblem] = useState<CheckProblem | null>(null);
  const [usage, setUsage] = useState(usageLog);
  const controller = useRef<AbortController | null>(null);

  // Leaving the page stops the wait; the call itself may still be billed.
  useEffect(() => () => controller.current?.abort(), []);

  useEffect(() => {
    if (!running) {
      return;
    }
    setElapsed(0);
    const timer = window.setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, [running]);

  const length = codePoints(claim.trim());
  const tooLong = length > CLAIM_MAX;
  // No key yet is not a reason to grey the button out: pressing it opens the panel.
  const canSubmit = !running && length > 0 && !tooLong && model !== undefined;

  const closePanel = useCallback(() => {
    setPanelOpen(false);
    opener.current?.focus();
  }, []);

  const changeProvider = (name: string) => {
    const next = providers.find((p) => p.name === name);
    if (!next) {
      return;
    }
    const stored = loadKey(name);
    setProviderName(name);
    setModelId(defaultModel(next)?.id ?? "");
    setKey(stored.key);
    setRemembered(stored.remembered);
  };

  const changeKey = (value: string) => {
    setKey(value);
    saveKey(providerName, value, remembered);
    if (problem?.kind === "key_refused") {
      setProblem(null);
    }
  };

  const changeRemember = (on: boolean) => {
    setRemembered(on);
    saveKey(providerName, key, on);
  };

  const forget = () => {
    forgetKey(providerName);
    setKey("");
    setRemembered(false);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit || model === undefined) {
      return;
    }
    if (key.trim() === "") {
      setPanelOpen(true);
      return;
    }
    const call = new AbortController();
    controller.current = call;
    const sent = claim.trim();
    setRunning(true);
    setResult(null);
    setProblem(null);
    keepCheck(null);
    try {
      const answer = await postVerify(
        // The reason comes back in the page's language (DESIGN 10.1, "Reply language from the page").
        { claim: sent, provider: provider.name, model: model.id, lang },
        key.trim(),
        call.signal,
      );
      setResult(answer);
      keepCheck({ claim: sent, result: answer });
      const u = answer.usage;
      recordUsage({
        at: Date.now(),
        model: u.reported_model ?? u.model,
        ok: true,
        calls: answer.attempts,
        totalMs: u.total_ms,
        inputTokens: u.input_tokens,
        cachedTokens: u.cached_input_tokens,
        costUsd: u.cost_usd,
      });
      setUsage(usageLog());
    } catch (error) {
      if (!call.signal.aborted) {
        const found = describeCheckError(error, navigator.onLine);
        // A refused key or an empty balance is not billed: nothing to list.
        const billable = found.kind !== "key_refused" && found.kind !== "balance";
        const entry = billable ? failureEntry(error, model.id) : null;
        if (entry !== null) {
          recordUsage(entry);
          setUsage(usageLog());
        }
        setProblem(found);
        if (found.kind === "key_refused") {
          setPanelOpen(true); // the fix is in the panel; the message waits there
        }
      }
    } finally {
      if (!call.signal.aborted) {
        setRunning(false);
      }
    }
  };

  const name = provider.display_name;
  const keyRefused = problem?.kind === "key_refused";
  const hasKey = key.trim() !== "";

  return (
    <>
      <form className={styles.form} onSubmit={(e) => void submit(e)} noValidate>
        <div className={styles.field}>
          <label htmlFor={`${ids}-claim`}>{t("check.claim.label")}</label>
          <textarea
            id={`${ids}-claim`}
            className={`${ui.field} ${styles.claim}`}
            value={claim}
            rows={3}
            placeholder={t("check.claim.placeholder", { name: PACK.display_name[lang] })}
            aria-invalid={tooLong || undefined}
            aria-describedby={`${ids}-count`}
            onChange={(e) => setClaim(e.target.value)}
          />
          <p id={`${ids}-count`} className={tooLong ? styles.countOver : styles.count}>
            {t("check.claim.count", { n: length, max: CLAIM_MAX })}
            {tooLong && ` ${t("check.claim.tooLong", { max: CLAIM_MAX })}`}
          </p>
        </div>

        <div className={`${ui.card} ${styles.status}`}>
          <Glyph name="key" />
          <p className={keyRefused ? styles.statusRefused : styles.statusText}>
            {keyRefused
              ? t("check.status.refused", { provider: name })
              : hasKey
                ? t("check.status.ready", { model: model?.id ?? "" })
                : t("check.status.none", { provider: name })}
          </p>
          <button ref={opener} type="button" className={ui.secondary} onClick={() => setPanelOpen(true)}>
            {hasKey && !keyRefused ? t("check.status.open") : t("check.status.fill")}
          </button>
        </div>

        <p className={styles.disclosure}>{t("check.disclosure", { provider: name })}</p>
        <button type="submit" className={`${ui.primary} ${styles.submit}`} disabled={!canSubmit}>
          {running ? t("check.running", { s: elapsed }) : t("check.submit")}
        </button>
      </form>

      {panelOpen && (
        <KeyPanel
          providers={providers}
          provider={provider}
          model={model}
          reference={defaultModel(provider)}
          keyValue={key}
          remembered={remembered}
          keyRefused={keyRefused}
          usage={usage}
          onProvider={changeProvider}
          onModel={setModelId}
          onKey={changeKey}
          onRemember={changeRemember}
          onForget={forget}
          onClose={closePanel}
        />
      )}
      {problem && !keyRefused && <ProblemCard problem={problem} provider={name} />}
      {result && (
        <CheckResult result={result} sources={sources.status === "ok" ? sources.data : null} />
      )}
    </>
  );
}
