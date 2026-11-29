import { useEffect, useState } from "react";

import Dashboard from "./Dashboard.jsx";
import Landing from "./Landing.jsx";

/**
 * Pages, chosen by the URL fragment. The public site is About us (the home
 * page), #/how-it-works and #/waitlist. The review dashboard sits at #/app,
 * linked from nowhere. It reads demo.json, which export_demo_data.py writes
 * locally from synthetic notes and which is never committed or deployed.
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

  useEffect(() => {
    const onChange = () => {
      setRoute(currentRoute());
      // A new page starts at its top, not at the scroll position of the last one.
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  if (route.startsWith("#/app")) return <Dashboard />;
  if (route.startsWith("#/how-it-works")) return <Landing page="how" />;
  if (route.startsWith("#/waitlist")) return <Landing page="waitlist" />;
  return <Landing page="about" />;
}
