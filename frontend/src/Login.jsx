/**
 * Where "Log in" leads until sign-in exists. Accounts will be by invitation
 * while Sihha is in early access, so this says that plainly and points back
 * to the waitlist, rather than showing a form that cannot work.
 */
export default function Login() {
  return (
    <div className="loading">
      <h1>Sign-in opens soon</h1>
      <p>
        Sihha is in early access, and accounts are by invitation while it is
        tested. <a href="#register">Register interest</a> to hear when it opens.
      </p>
      <p>
        <a href="#/">Back to Sihha</a>
      </p>
    </div>
  );
}
