// The key panel (DESIGN 10.1, "Settings panel for the key"): provider, model,
// key, remember / forget, a short guide to getting a key, and this tab's usage. /check shows only
// the task and a status row that opens this.
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import type { ModelOut, ProviderOut } from "../api/agent";
import { useT } from "../display/DisplayContext";
import { safeHref } from "../search/filters";
import { Glyph } from "../ui/Glyph";
import ui from "../ui/controls.module.css";
import sheet from "../ui/sheet.module.css";
import { costRatio } from "./cost";
import styles from "./KeyPanel.module.css";
import type { UsageEntry } from "./session";
import { UsageBlock } from "./UsageBlock";

interface Props {
  providers: ProviderOut[];
  provider: ProviderOut;
  model: ModelOut | undefined;
  reference: ModelOut | undefined;
  keyValue: string;
  remembered: boolean;
  keyRefused: boolean;
  usage: readonly UsageEntry[];
  onProvider: (name: string) => void;
  onModel: (id: string) => void;
  onKey: (value: string) => void;
  onRemember: (on: boolean) => void;
  onForget: () => void;
  onClose: () => void;
}

/** The link's text: the address without the scheme, so a visitor can read where it goes. */
function shown(href: string): string {
  return href.replace(/^https?:\/\//, "").replace(/\/$/, "");
}

export function KeyPanel(props: Props) {
  const { providers, provider, model, reference, keyValue, remembered, keyRefused, onClose } = props;
  const t = useT();
  const ids = useId();
  const [showKey, setShowKey] = useState(false);
  const keyField = useRef<HTMLInputElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  // Read once, on opening: an empty or refused key is what the visitor came to fix,
  // and typing must not move the focus afterwards.
  const keyFirst = useRef(keyValue === "" || keyRefused);

  // A layout effect runs in the same commit that shows the dialog, so there is no
  // moment when the dialog is on screen and the focus is still behind it.
  useLayoutEffect(() => {
    (keyFirst.current ? keyField.current : closeButton.current)?.focus();
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const name = provider.display_name;
  const ratio = model && reference && model.id !== reference.id ? costRatio(model, reference) : null;
  const keyPage = safeHref(provider.key_url);

  return (
    <div className={sheet.backdrop} onClick={onClose}>
      <div
        className={`${sheet.sheet} ${styles.panel}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={`${ids}-title`}
        onClick={(event) => event.stopPropagation()}
      >
        <div className={styles.head}>
          <h2 id={`${ids}-title`}>
            <Glyph name="key" />
            <span>{t("check.panel.title")}</span>
          </h2>
          <button ref={closeButton} type="button" className={ui.iconButton} onClick={onClose}>
            <span className="visually-hidden">{t("check.panel.close")}</span>
            <span aria-hidden="true">{"\u00d7"}</span>
          </button>
        </div>

        <div className={styles.body}>
          <div className={styles.field}>
            {providers.length > 1 ? (
              <>
                <label htmlFor={`${ids}-provider`}>{t("check.provider")}</label>
                <select
                  id={`${ids}-provider`}
                  className={ui.field}
                  value={provider.name}
                  onChange={(e) => props.onProvider(e.target.value)}
                >
                  {providers.map((p) => (
                    <option key={p.name} value={p.name}>
                      {p.display_name}
                    </option>
                  ))}
                </select>
              </>
            ) : (
              <p className={styles.line}>{t("check.provider.line", { provider: name })}</p>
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
                    onChange={() => props.onModel(m.id)}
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
                ref={keyField}
                id={`${ids}-key`}
                className={ui.field}
                type={showKey ? "text" : "password"}
                autoComplete="off"
                spellCheck={false}
                autoCapitalize="off"
                value={keyValue}
                aria-invalid={keyRefused || undefined}
                aria-describedby={keyRefused ? `${ids}-key-error` : undefined}
                onChange={(e) => props.onKey(e.target.value)}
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
                  onChange={(e) => props.onRemember(e.target.checked)}
                />
                {t("check.key.remember")}
              </label>
              <button
                type="button"
                className={ui.secondary}
                onClick={props.onForget}
                disabled={keyValue === "" && !remembered}
              >
                {t("check.key.forget")}
              </button>
            </div>
          </div>

          <section className={styles.guide} aria-labelledby={`${ids}-guide`}>
            <h3 id={`${ids}-guide`}>
              <Glyph name="guide" />
              <span>{t("check.guide.title", { provider: name })}</span>
            </h3>
            <ol>
              <li>
                {t("check.guide.step1", { provider: name })}
                {keyPage !== null && (
                  <>
                    {" "}
                    <a href={keyPage} target="_blank" rel="noopener noreferrer">
                      {shown(keyPage)}
                    </a>
                  </>
                )}
              </li>
              <li>{t("check.guide.step2")}</li>
              <li>{t("check.guide.step3")}</li>
              <li>{t("check.guide.step4")}</li>
            </ol>
            <ul className={styles.tips}>
              <li>
                <Glyph name="warning" />
                <span>{t("check.tip.share")}</span>
              </li>
              <li>
                <Glyph name="renew" />
                <span>{t("check.tip.lost", { provider: name })}</span>
              </li>
              <li>
                <Glyph name="lock" />
                <span>{t("check.tip.kept")}</span>
              </li>
            </ul>
          </section>

          <UsageBlock provider={provider} entries={props.usage} headingId={`${ids}-usage`} />

          <p className={styles.note}>{t("check.disclosure", { provider: name })}</p>
        </div>

        <button type="button" className={`${ui.primary} ${styles.done}`} onClick={onClose}>
          {t("check.panel.done")}
        </button>
      </div>
    </div>
  );
}
