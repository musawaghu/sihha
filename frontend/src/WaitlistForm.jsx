import { useState } from "react";

/**
 * Register interest.
 *
 * Posts to whatever endpoint `VITE_WAITLIST_ENDPOINT` names — a form service
 * (Formspree, Tally, Basin) or, later, Sihha's own API. The form stays on the
 * page rather than linking out to a Google Form: bouncing someone to another
 * tab is where most of them stop.
 *
 * Two things this deliberately does not do. It does not collect anything that
 * could be clinical, because a waitlist has no business holding it. And it
 * does not pretend to rate-limit: a static page cannot. That belongs to the
 * endpoint, and every service named above does it.
 */

const ROLES = [
  "Clinical analytics / data science",
  "Care management / utilisation review",
  "Health information management",
  "Clinician",
  "Investor",
  "Something else",
];

const ENDPOINT = import.meta.env.VITE_WAITLIST_ENDPOINT ?? "";
const MAX = { email: 254, name: 120, organisation: 160, note: 1000 };

export default function WaitlistForm() {
  const [state, setState] = useState("idle"); // idle | sending | sent | failed
  const [message, setMessage] = useState("");

  async function submit(event) {
    event.preventDefault();
    if (state === "sending" || state === "sent") return;

    const form = new FormData(event.target);
    const payload = Object.fromEntries(
      [...form.entries()].map(([key, value]) => [
        key,
        String(value).trim().slice(0, MAX[key] ?? 200),
      ]),
    );

    // The honeypot is a field no person can see and no person fills in. A bot
    // fills every field it finds, so anything here means the submission is
    // automated -- drop it, and tell the sender it worked, because saying
    // "rejected" is how a bot learns to try again.
    if (payload._gotcha) {
      setState("sent");
      return;
    }
    delete payload._gotcha;

    if (!ENDPOINT) {
      setState("failed");
      setMessage(
        "No waitlist endpoint is configured. Set VITE_WAITLIST_ENDPOINT and rebuild.",
      );
      return;
    }

    setState("sending");
    try {
      const response = await fetch(ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(payload),
      });
      if (!response.ok) throw new Error(`the form service returned ${response.status}`);
      setState("sent");
    } catch (cause) {
      setState("failed");
      setMessage(`That did not send — ${cause.message}. Try again in a moment.`);
    }
  }

  if (state === "sent") {
    return (
      <div className="card waitlist-done">
        <h3>You're on the list</h3>
        <p>
          I'll be in touch. If you work inside a hospital, expect a short note
          asking for twenty minutes — not a pitch, and there is nothing to buy
          yet.
        </p>
      </div>
    );
  }

  return (
    <form className="card waitlist" onSubmit={submit} noValidate={false}>
      {/* Names the email Formspree sends, so a real enquiry is not lost in a
          folder of unlabelled form mail. */}
      <input type="hidden" name="_subject" value="Sihha — register interest" />
      <input
        type="text"
        name="_gotcha"
        tabIndex={-1}
        autoComplete="off"
        aria-hidden="true"
        style={{ position: "absolute", left: "-9999px", width: "1px", height: "1px" }}
      />

      <div className="field">
        <label htmlFor="wl-email">Email</label>
        <input
          id="wl-email"
          name="email"
          type="email"
          required
          maxLength={MAX.email}
          autoComplete="email"
          placeholder="you@hospital.org"
        />
      </div>

      <div className="field-row">
        <div className="field">
          <label htmlFor="wl-name">Name</label>
          <input id="wl-name" name="name" type="text" maxLength={MAX.name} autoComplete="name" />
        </div>
        <div className="field">
          <label htmlFor="wl-org">Organisation</label>
          <input
            id="wl-org"
            name="organisation"
            type="text"
            maxLength={MAX.organisation}
            autoComplete="organization"
          />
        </div>
      </div>

      <div className="field">
        <label htmlFor="wl-role">What do you do?</label>
        <select id="wl-role" name="role" defaultValue="">
          <option value="" disabled>
            Select one
          </option>
          {ROLES.map((role) => (
            <option key={role} value={role}>
              {role}
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <label htmlFor="wl-note">
          What would you want it to do? <span className="optional">optional</span>
        </label>
        <textarea id="wl-note" name="note" rows={3} maxLength={MAX.note} />
      </div>

      {state === "failed" && (
        <p className="form-error" role="alert">
          {message}
        </p>
      )}

      <div className="field-actions">
        <button type="submit" className="button-primary" disabled={state === "sending"}>
          {state === "sending" ? "Sending…" : "Register interest"}
        </button>
        <p className="form-note">
          Your address is used to email you about Sihha and nothing else. No
          clinical information belongs in this form.
        </p>
      </div>
    </form>
  );
}
