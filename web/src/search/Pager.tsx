// Prev / next with the page in the URL (DESIGN 9.1 item 4), not "load more".
import { Link } from "react-router";
import { useT } from "../display/DisplayContext";
import ui from "../ui/controls.module.css";
import { searchHref } from "./url";
import type { SearchQuery } from "./url";
import styles from "./Pager.module.css";

export function pageCount(total: number, pageSize: number): number {
  return Math.max(1, Math.ceil(total / pageSize));
}

export function Pager({ query, total, pageSize }: { query: SearchQuery; total: number; pageSize: number }) {
  const t = useT();
  const pages = pageCount(total, pageSize);
  if (pages <= 1) {
    return null;
  }
  const page = query.page;
  const to = (n: number) => searchHref({ ...query, page: n });
  return (
    <nav className={styles.pager} aria-label={t("pager.label")}>
      {page > 1 ? (
        <Link className={ui.secondary} to={to(page - 1)} rel="prev">
          <span aria-hidden="true">{"\u2190"}</span>
          {t("pager.prev")}
        </Link>
      ) : (
        <span aria-hidden="true" />
      )}
      <span className={styles.where}>{t("pager.page", { page, pages })}</span>
      {page < pages ? (
        <Link className={ui.secondary} to={to(page + 1)} rel="next">
          {t("pager.next")}
          <span aria-hidden="true">{"\u2192"}</span>
        </Link>
      ) : (
        <span aria-hidden="true" />
      )}
    </nav>
  );
}
