import { createClient } from "@supabase/supabase-js";
import { useEffect, useState } from "react";

/**
 * Sign-in and private results, through Supabase.
 *
 * The anon key is a publishable key: it is meant to ship in the browser, and
 * on its own it reads nothing. The `results` bucket answers only a signed-in
 * user, under a row-level security policy on Supabase's side. That server-side
 * check is the gate, not anything in this bundle.
 *
 * Both values are read at build time (frontend/.env, or the Vercel project's
 * environment). Without them `supabase` is null and the login page says that
 * sign-in is not set up.
 */
const url = import.meta.env.VITE_SUPABASE_URL;
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

export const supabase = url && anonKey ? createClient(url, anonKey) : null;

export const RESULTS_BUCKET = "results";

/** The current session: undefined while checking, null when signed out. */
export function useSession() {
  const [session, setSession] = useState(undefined);

  useEffect(() => {
    if (!supabase) {
      setSession(null);
      return undefined;
    }
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => data.subscription.unsubscribe();
  }, []);

  return session;
}
