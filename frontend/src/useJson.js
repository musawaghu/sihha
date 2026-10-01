import { useEffect, useState } from "react";

/**
 * One of the site's own JSON files, fetched once.
 *
 * `error` is set when the file doesn't arrive, so a page can tell "still
 * loading" from "didn't load". Treating both as null left the landing page
 * saying "still loading" forever after a failed fetch.
 */
export function useJson(name) {
  const [state, setState] = useState({ data: null, error: null });

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}${name}`)
      .then((response) => {
        if (!response.ok) throw new Error(`${name} — ${response.status}`);
        return response.json();
      })
      .then(
        (data) => setState({ data, error: null }),
        (cause) => setState({ data: null, error: cause.message }),
      );
  }, [name]);

  return state;
}
