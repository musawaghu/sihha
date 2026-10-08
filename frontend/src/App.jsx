import { useEffect, useState } from "react";

import Dashboard from "./Dashboard.jsx";
import Landing from "./Landing.jsx";
import Login from "./Login.jsx";
import { useSession } from "./supabase.js";

/**
 * Three pages, chosen by the URL fragment: the public landing page, #/login,
 * and the review dashboard at #/app.
 *
 * The dashboard needs a signed-in session, but this redirect is only manners.
 * The real gate is on Supabase's side: the results it shows come from a
 * private bucket that answers a signed-in user and no one else.
 */
export default function App() {
  const [route, setRoute] = useState(() => window.location.hash);
  const session = useSession();

  useEffect(() => {
    const onChange = () => setRoute(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  if (route.startsWith("#/app")) {
    if (session === undefined) return <div className="loading">Checking sign-in…</div>;
    if (!session) return <Redirect to="#/login" />;
    return <Dashboard />;
  }
  if (route.startsWith("#/login")) return <Login session={session} />;
  return <Landing />;
}

function Redirect({ to }) {
  useEffect(() => {
    window.location.hash = to;
  }, [to]);
  return null;
}
