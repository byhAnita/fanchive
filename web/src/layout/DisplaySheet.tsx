// The display settings sheet (DESIGN 9.1 second round): theme, text size,
// language. Each choice applies at once and is kept on the device.
import { useEffect } from "react";
import { useDisplay, useT } from "../display/DisplayContext";
import type { Display } from "../display/settings";
import type { MessageKey } from "../i18n/messages";
import styles from "./DisplaySheet.module.css";

interface Group<K extends keyof Display> {
  field: K;
  legend: MessageKey;
  options: { value: Display[K]; label: MessageKey }[];
}

const GROUPS = [
  {
    field: "theme",
    legend: "display.theme",
    options: [
      { value: "system", label: "display.theme.system" },
      { value: "light", label: "display.theme.light" },
      { value: "dark", label: "display.theme.dark" },
    ],
  } satisfies Group<"theme">,
  {
    field: "text",
    legend: "display.text",
    options: [
      { value: "standard", label: "display.text.standard" },
      { value: "large", label: "display.text.large" },
    ],
  } satisfies Group<"text">,
  {
    field: "lang",
    legend: "display.lang",
    options: [
      { value: "zh", label: "display.lang.zh" },
      { value: "en", label: "display.lang.en" },
    ],
  } satisfies Group<"lang">,
];

export function DisplaySheet({ onClose }: { onClose: () => void }) {
  const { display, setDisplay } = useDisplay();
  const t = useT();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className={styles.backdrop} onClick={onClose}>
      <div
        className={styles.sheet}
        role="dialog"
        aria-modal="true"
        aria-labelledby="display-title"
        onClick={(event) => event.stopPropagation()}
      >
        <h2 id="display-title">{t("display.title")}</h2>
        {GROUPS.map((group) => (
          <fieldset key={group.field} className={styles.group}>
            <legend>{t(group.legend)}</legend>
            <div className={styles.options}>
              {group.options.map((option) => (
                <label key={option.value} className={styles.option}>
                  <input
                    type="radio"
                    name={group.field}
                    value={option.value}
                    checked={display[group.field] === option.value}
                    onChange={() => setDisplay({ ...display, [group.field]: option.value })}
                  />
                  <span>{t(option.label)}</span>
                </label>
              ))}
            </div>
            {group.field === "lang" && <p className={styles.note}>{t("display.lang.note")}</p>}
          </fieldset>
        ))}
        <button type="button" className={styles.done} onClick={onClose}>
          {t("display.close")}
        </button>
      </div>
    </div>
  );
}
