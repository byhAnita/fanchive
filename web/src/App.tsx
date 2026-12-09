// Routes (DESIGN 9.2 7b). The search URL uses the API's own parameter names, so
// a shared link is the query. /search and /d/:id are filled in 7c.
import { Link, createBrowserRouter } from "react-router";
import type { RouteObject } from "react-router";
import { About } from "./about/About";
import { useT } from "./display/DisplayContext";
import { Home } from "./home/Home";
import { Layout } from "./layout/Layout";
import { PACK } from "./pack";

function Placeholder() {
  const t = useT();
  return <p style={{ padding: "1rem" }}>{t("placeholder.body")}</p>;
}

function NotFound() {
  const t = useT();
  return (
    <p style={{ padding: "1rem" }}>
      {t("notFound.body")} <Link to="/">{t("notFound.home")}</Link>
    </p>
  );
}

export const ROUTES: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { index: true, element: <Home /> },
      { path: "about", element: <About pack={PACK} /> },
      { path: "search", element: <Placeholder /> },
      { path: "d/:id", element: <Placeholder /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];

/** The base path comes from Vite (BASE_URL), never from the hostname. */
export function createAppRouter() {
  return createBrowserRouter(ROUTES, { basename: import.meta.env.BASE_URL });
}
