// A refused query field (422): a line in the UI language, and the API's own
// message small under it (DESIGN 9.1 item 7: Postgres's regex message is English).
import { useT } from "../display/DisplayContext";
import type { FieldError } from "../api/errors";
import styles from "./FieldMessage.module.css";

export function FieldMessage({ id, errors }: { id?: string; errors: FieldError[] }) {
  const t = useT();
  return (
    <div id={id} className={styles.message}>
      {errors.map((error, index) => (
        <p key={index}>
          {t(error.type === "bad_regex" ? "error.badRegex" : "error.badField")}
          {error.message !== "" && <small className={styles.raw}>{error.message}</small>}
        </p>
      ))}
    </div>
  );
}
