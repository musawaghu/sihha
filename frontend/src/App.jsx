import { useEffect, useState } from "react";

import Dashboard from "./Dashboard.jsx";
import Landing from "./Landing.jsx";
import Login from "./Login.jsx";

/**
 * Three pages, chosen by the URL fragment. The landing page is public; the
 * dashboard sits at #/app and is linked from nowhere; #/login is where the
 * landing page's "Log in" leads.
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

  if (route.startsWith("#/app")) return <Dashboard />;
  if (route.startsWith("#/login")) return <Login />;
  return <Landing />;
}
