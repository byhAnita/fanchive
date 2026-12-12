// The fact-check page, /check (DESIGN 10.1, 3-4 details). The visitor brings
// their own key; each check is one paid call, so nothing here retries on its own.
import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { fetchProviders, postVerify } from "../api/agent";
import type { ModelOut, ProviderOut, VerifyResponse } from "../api/agent";
import { useSources } from "../api/client";
import { describeCheckError } from "../api/errors";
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
import { CLAIM_MAX, codePoints, costRatio } from "./cost";
import { forgetKey, loadKey, saveKey } from "./keyStore";
import { keepCheck, lastCheck } from "./session";
import styles from "./Check.module.css";

/** Title and body of each problem shown as a card (key_refused sits under the key field). */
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
  const [showKey, setShowKey] = useState(false);
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [result, setResult] = useState<VerifyResponse | null>(() => lastCheck()?.result ?? null);
  const [problem, setProblem] = useState<CheckProblem | null>(null);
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
  const canSubmit = !running && length > 0 && !tooLong && key.trim() !== "" && model !== undefined;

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
    const call = new AbortController();
    controller.current = call;
    const sent = claim.trim();
    setRunning(true);
    setResult(null);
    setProblem(null);
    keepCheck(null);
    try {
      const answer = await postVerify(
        { claim: sent, provider: provider.name, model: model.id },
        key.trim(),
        call.signal,
      );
      setResult(answer);
      keepCheck({ claim: sent, result: answer });
    } catch (error) {
      if (!call.signal.aborted) {
        setProblem(describeCheckError(error, navigator.onLine));
      }
    } finally {
      if (!call.signal.aborted) {
        setRunning(false);
      }
    }
  };

  const name = provider.display_name;
  const keyRefused = problem?.kind === "key_refused";
  const reference = defaultModel(provider);
  const ratio = model && reference && model.id !== reference.id ? costRatio(model, reference) : null;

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

        <div className={styles.field}>
          {providers.length > 1 ? (
            <>
              <label htmlFor={`${ids}-provider`}>{t("check.provider")}</label>
              <select
                id={`${ids}-provider`}
                className={ui.field}
                value={providerName}
                onChange={(e) => changeProvider(e.target.value)}
              >
                {providers.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.display_name}
                  </option>
                ))}
              </select>
            </>
          ) : (
            <p className={styles.providerLine}>{t("check.provider.line", { provider: name })}</p>
          )}
        </div>

        <fieldset className={styles.field}>
          <legend>{t("check.model")}</legend>
          <div className={ui.segmented}>
            {provider.models.map((m) => (
              <label key={m.id} className={ui.segment}>
                <input
                  type="radio"
                  name={`${ids}-model`}
                  value={m.id}
                  checked={model?.id === m.id}
                  onChange={() => setModelId(m.id)}
                />
                {m.id}
                {m.default && ` (${t("check.model.default")})`}
              </label>
            ))}
          </div>
          {ratio !== null && model && reference && (
            <p className={styles.muted}>
              {t("check.model.ratio", { model: model.id, base: reference.id, n: ratio })}
            </p>
          )}
        </fieldset>

        <div className={styles.field}>
          <label htmlFor={`${ids}-key`}>{t("check.key.label", { provider: name })}</label>
          <div className={styles.keyRow}>
            <input
              id={`${ids}-key`}
              className={ui.field}
              type={showKey ? "text" : "password"}
              autoComplete="off"
              spellCheck={false}
              autoCapitalize="off"
              value={key}
              aria-invalid={keyRefused || undefined}
              aria-describedby={keyRefused ? `${ids}-key-error` : undefined}
              onChange={(e) => changeKey(e.target.value)}
            />
            <button
              type="button"
              className={ui.secondary}
              aria-pressed={showKey}
              onClick={() => setShowKey((s) => !s)}
            >
              {showKey ? t("check.key.hide") : t("check.key.show")}
            </button>
          </div>
          {keyRefused && (
            <p id={`${ids}-key-error`} className={styles.keyError} role="alert">
              {/* No "may have been billed" here: a provider does not bill a key it refused. */}
              {t("check.error.keyRefused", { provider: name })}
            </p>
          )}
          <div className={styles.keyActions}>
            <label className={ui.toggleChip}>
              <input
                type="checkbox"
                checked={remembered}
                onChange={(e) => changeRemember(e.target.checked)}
              />
              {t("check.key.remember")}
            </label>
            <button type="button" className={ui.secondary} onClick={forget} disabled={key === "" && !remembered}>
              {t("check.key.forget")}
            </button>
          </div>
        </div>

        <p className={styles.disclosure}>{t("check.disclosure", { provider: name })}</p>

        <button type="submit" className={`${ui.primary} ${styles.submit}`} disabled={!canSubmit}>
          {running ? t("check.running", { s: elapsed }) : t("check.submit")}
        </button>
      </form>

      {problem && !keyRefused && <ProblemCard problem={problem} provider={name} />}
      {result && (
        <CheckResult result={result} sources={sources.status === "ok" ? sources.data : null} />
      )}
    </>
  );
}
