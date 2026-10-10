import { useEffect, useState } from "react";

import { supabase } from "./supabase.js";

/**
 * Sign-in for the private review dashboard.
 *
 * Accounts are by invitation: public sign-ups are switched off in Supabase,
 * so there is no "create account" here. Supabase rate-limits sign-in attempts
 * on its side. The email is trimmed and both fields are length-capped; neither
 * is ever rendered back as HTML.
 */
export default function Login({ session }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  // Already signed in, or just signed in: go to the dashboard.
  useEffect(() => {
    if (session) window.location.hash = "#/app";
  }, [session]);

  if (!supabase) {
    return (
      <div className="loading">
        <h1>Sign-in opens soon</h1>
        <p>
          Sihha is in early access, and accounts are by invitation while it is
          tested. <a href="#/waitlist">Join the waitlist</a> to hear when it opens.
        </p>
        <p>
          <a href="#/">Back to Sihha</a>
        </p>
      </div>
    );
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const { error: failure } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    });
    setBusy(false);
    if (failure) setError(describe(failure));
  }

  return (
    <div className="login">
      <a className="wordmark" href="#/">
        Sihha
      </a>
      <form className="login-card" onSubmit={submit} noValidate>
        <h1>Log in</h1>
        <p className="login-note">
          Accounts are by invitation while Sihha is in early access.
        </p>
        <div className="field">
          <label htmlFor="login-email">Email</label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            maxLength={254}
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="login-password">Password</label>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            maxLength={128}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button
          className="button-primary"
          type="submit"
          disabled={busy || !email.trim() || !password}
        >
          {busy ? "Logging in…" : "Log in"}
        </button>
      </form>
    </div>
  );
}

/** Say what went wrong and what to do, in plain words. */
function describe(failure) {
  if (failure.status === 429) {
    return "Too many attempts. Wait a minute, then try again.";
  }
  if (failure.status === 400 || /invalid login credentials/i.test(failure.message ?? "")) {
    return "That email and password don't match an account.";
  }
  if (!failure.status) {
    return "Couldn't reach the sign-in service. Check your connection and try again.";
  }
  return "Sign-in didn't work. Try again in a moment.";
}
