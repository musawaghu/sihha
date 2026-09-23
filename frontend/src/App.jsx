import { useEffect, useState } from "react";

import Dashboard from "./Dashboard.jsx";
import Landing from "./Landing.jsx";

/**
 * Two pages, chosen by the URL fragment. The landing page is public; the
 * dashboard sits at #/app and is linked from nowhere.
 *
 * A fragment is not a lock, and this is not pretending to be one — it keeps
 * the review tool out of the way of a visitor while the data is synthetic.
 * Real access control arrives with the API, when there is a real document
 * behind it to protect.
 */
export default function App() {
  const [route, setRoute] = useState(() => window.location.hash);

  useEffect(() => {
    const onChange = () => setRoute(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  return route.startsWith("#/app") ? <Dashboard /> : <Landing />;
}
