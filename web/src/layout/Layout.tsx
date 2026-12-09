// The header above every page (DESIGN 9.3): the name on the left; on the right
// four square buttons, theme, text size, language and About. Each shows what a
// tap gives and applies it at once; there is no settings sheet. No tab bar in
// v1 (DESIGN 9.1: a section that does not exist yet gets no tab).
import { Link, Outlet } from "react-router";
import { useDisplay, useT } from "../display/DisplayContext";
import { toggleLang, toggleText, toggleTheme } from "../display/settings";
import { iconFor } from "../icons";
import { PACK } from "../pack";
import { Glyph } from "../ui/Glyph";
import ui from "../ui/controls.module.css";
import styles from "./Layout.module.css";

export function Layout() {
  const t = useT();
  const { display, setDisplay, scheme } = useDisplay();
  const lang = display.lang;
  const Icon = iconFor(PACK.theme.icon);
  const nextTheme = toggleTheme(scheme);
  const nextText = toggleText(display.text);
  const nextLang = toggleLang(lang);
  return (
    <>
      <header className={styles.header}>
        <Link to="/" className={styles.home} aria-label={t("header.home")}>
          {Icon && <Icon className={styles.mark} />}
          {PACK.display_name[lang]}
        </Link>
        <nav className={styles.actions} aria-label={t("header.settings")}>
          <button
            type="button"
            className={ui.iconButton}
            aria-label={t(nextTheme === "dark" ? "header.toDark" : "header.toLight")}
            onClick={() => setDisplay({ ...display, theme: nextTheme })}
          >
            <Glyph name={nextTheme === "dark" ? "dark" : "light"} />
          </button>
          <button
            type="button"
            className={ui.iconButton}
            aria-label={t(nextText === "large" ? "header.toLarge" : "header.toStandard")}
            onClick={() => setDisplay({ ...display, text: nextText })}
          >
            <span aria-hidden="true">{nextText === "large" ? "A+" : "A"}</span>
          </button>
          <button
            type="button"
            className={ui.iconButton}
            aria-label={t(nextLang === "en" ? "header.toEn" : "header.toZh")}
            onClick={() => setDisplay({ ...display, lang: nextLang })}
          >
            {nextLang === "en" ? <span aria-hidden="true">EN</span> : <Glyph name="zh" />}
          </button>
          <Link to="/about" className={ui.iconButton} aria-label={t("header.about")}>
            <Glyph name="about" />
          </Link>
        </nav>
      </header>
      <main className={styles.main}>
        <Outlet />
      </main>
    </>
  );
}
