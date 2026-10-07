import { useEffect, useState } from "react";

import { RESULTS_BUCKET, supabase } from "./supabase.js";

/**
 * The result sets in the private bucket, published by
 * scripts/publish_results.py. Listing and downloading both go out with the
 * signed-in user's session; signed out, the bucket answers nothing.
 */
export function useResultSets() {
  const [state, setState] = useState({ sets: null, error: null });

  useEffect(() => {
    supabase.storage
      .from(RESULTS_BUCKET)
      .list("", { limit: 100, sortBy: { column: "name", order: "asc" } })
      .then(({ data, error }) => {
        if (error) setState({ sets: null, error: error.message });
        else
          setState({
            sets: data.map((file) => file.name).filter((name) => name.endsWith(".json")),
            error: null,
          });
      });
  }, []);

  return state;
}

/** One result set, downloaded and parsed. `name` null means none yet. */
export function useResultSet(name) {
  const [state, setState] = useState({ data: null, error: null });

  useEffect(() => {
    if (!name) return undefined;
    let current = true;
    setState({ data: null, error: null });
    supabase.storage
      .from(RESULTS_BUCKET)
      .download(name)
      .then(async ({ data, error }) => {
        if (!current) return;
        if (error) {
          setState({ data: null, error: error.message });
          return;
        }
        try {
          setState({ data: JSON.parse(await data.text()), error: null });
        } catch {
          setState({ data: null, error: `${name} is not a result set this page can read` });
        }
      });
    return () => {
      current = false;
    };
  }, [name]);

  return state;
}
