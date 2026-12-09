import { Link } from "react-router";
import { useSources } from "../api/client";
import { useT } from "../display/DisplayContext";
import { PACK } from "../pack";
import { Cover } from "./Cover";
import { YearStrip } from "./YearStrip";
import { FROM_START_HREF } from "./strip";
import styles from "./Home.module.css";

export function Home() {
  const t = useT();
  const sources = useSources();
  return (
    <>
      <Cover pack={PACK} />
      <section className={styles.section}>
        <h2>{t("strip.title")}</h2>
        <YearStrip sources={sources} />
        <Link className={styles.fromStart} to={FROM_START_HREF}>
          <strong>{t("home.fromStart")}</strong>
          <span>{t("home.fromStart.note")}</span>
        </Link>
      </section>
    </>
  );
}
