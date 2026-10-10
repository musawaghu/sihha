import { useEffect, useState } from "react";

import Dashboard from "./Dashboard.jsx";
import Landing from "./Landing.jsx";
import Login from "./Login.jsx";
import { useSession } from "./supabase.js";

/**
 * Pages, chosen by the URL fragment. The public site is About us (the home
 * page), #/how-it-works and #/waitlist. #/login and the review dashboard at
 * #/app are kept but not linked while sign-in is on hold.
 *
 * The dashboard needs a signed-in session, but this redirect is only manners.
 * The real gate is on Supabase's side: the results it shows come from a
 * private bucket that answers a signed-in user and no one else.
 */

// The site used to be one page with section anchors. Links to those anchors
// are already shared, so each one goes to the page its section now lives on.
const LEGACY_ANCHORS = {
  "#how": "#/how-it-works",
  "#demo": "#/how-it-works",
  "#cohort": "#/how-it-works",
  "#evidence": "#/how-it-works",
  "#register": "#/waitlist",
};

function currentRoute() {
  const moved = LEGACY_ANCHORS[window.location.hash];
  // replaceState, so the back button doesn't return to the old anchor.
  if (moved) window.history.replaceState(null, "", moved);
  return window.location.hash;
}

export default function App() {
  const [route, setRoute] = useState(currentRoute);
  const session = useSession();

  useEffect(() => {
    const onChange = () => {
      setRoute(currentRoute());
      // A new page starts at its top, not at the scroll position of the last one.
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  if (route.startsWith("#/app")) {
    if (session === undefined) return <div className="loading">Checking sign-in…</div>;
    if (!session) return <Redirect to="#/login" />;
    return <Dashboard />;
  }
  if (route.startsWith("#/login")) return <Login session={session} />;
  if (route.startsWith("#/how-it-works")) return <Landing page="how" />;
  if (route.startsWith("#/waitlist")) return <Landing page="waitlist" />;
  return <Landing page="about" />;
}

function Redirect({ to }) {
  useEffect(() => {
    window.location.hash = to;
  }, [to]);
  return null;
}
