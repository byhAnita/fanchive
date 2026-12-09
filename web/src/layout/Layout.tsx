// Header with the two buttons (Display, About) above every page; no tab bar in v1
// (DESIGN 9.1: a section that does not exist yet gets no tab).
import { useCallback, useState } from "react";
import { Link, Outlet } from "react-router";
import { useLang, useT } from "../display/DisplayContext";
import { PACK } from "../pack";
import { DisplaySheet } from "./DisplaySheet";
import styles from "./Layout.module.css";

export function Layout() {
  const t = useT();
  const lang = useLang();
  const [sheetOpen, setSheetOpen] = useState(false);
  const close = useCallback(() => setSheetOpen(false), []);
  return (
    <>
      <header className={styles.header}>
        <Link to="/" className={styles.home} aria-label={t("header.home")}>
          {PACK.display_name[lang]}
        </Link>
        <nav className={styles.actions}>
          <button type="button" onClick={() => setSheetOpen(true)}>
            {t("header.display")}
          </button>
          <Link to="/about">{t("header.about")}</Link>
        </nav>
      </header>
      <main className={styles.main}>
        <Outlet />
      </main>
      {sheetOpen && <DisplaySheet onClose={close} />}
    </>
  );
}
