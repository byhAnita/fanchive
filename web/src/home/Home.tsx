import { Link, useNavigate } from "react-router";
import { useSources } from "../api/client";
import { IS_STATIC } from "../api/mode";
import { useLang, useT } from "../display/DisplayContext";
import { PACK } from "../pack";
import { SearchBar } from "../search/SearchBar";
import { boxQuery, searchHref } from "../search/url";
import { Glyph } from "../ui/Glyph";
import { Cover } from "./Cover";
import { YearStrip } from "./YearStrip";
import { FROM_START_HREF } from "./strip";
import styles from "./Home.module.css";

export function Home() {
  const t = useT();
  const lang = useLang();
  const sources = useSources();
  const navigate = useNavigate();
  return (
    <>
      <Cover pack={PACK} />
      {!IS_STATIC && (
        <section className={styles.search}>
          <SearchBar initial="" onSearch={(text) => void navigate(searchHref(boxQuery(text)))} />
        </section>
      )}
      <section className={styles.section}>
        <h2>
          <Glyph name="years" />
          <span>{t("strip.title")}</span>
        </h2>
        <YearStrip sources={sources} />
        <Link className={styles.fromStart} to={FROM_START_HREF}>
          <Glyph name="fromStart" />
          <span className={styles.fromStartText}>
            <strong>{t("home.fromStart")}</strong>
            <span>{t("home.fromStart.note")}</span>
          </span>
          <span className={styles.chevron} aria-hidden="true">
            {"\u203a"}
          </span>
        </Link>
        {/* The fact-check needs the server (DESIGN 10.1, 3-4 details): no card in static mode. */}
        {!IS_STATIC && (
          <Link className={styles.fromStart} to="/check">
            <Glyph name="check" />
            <span className={styles.fromStartText}>
              <strong>{t("home.check")}</strong>
              <span>{t("home.check.note", { name: PACK.display_name[lang] })}</span>
            </span>
            <span className={styles.chevron} aria-hidden="true">
              {"\u203a"}
            </span>
          </Link>
        )}
      </section>
    </>
  );
}
