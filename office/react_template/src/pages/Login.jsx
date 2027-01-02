import { useState } from "react";
import { Section } from "../ui.jsx";

// sign out, and change the admin password
export function Account({ onChange, onSignOut }) {
  const [done, setDone] = useState("");
  async function submit(event) {
    event.preventDefault();
    const form = event.target, { next, again } = Object.fromEntries(new FormData(form));
    if (next !== again) return setDone("The two passwords are not the same.");
    if (await onChange(next)) {
      form.reset();
      setDone("Password changed.");
    } else setDone("");
  }
  return (
    <>
      <h2>Account</h2>
      <form className="panel narrow" onSubmit={submit}>
        <label>New password<input name="next" type="password" required minLength={8} autoComplete="new-password" /></label>
        <label>New password again<input name="again" type="password" required minLength={8} autoComplete="new-password" /></label>
        <button className="button">Change password</button>
        <p className="note" role="status">{done}</p>
      </form>
      <p className="center"><button className="mini" onClick={onSignOut}>Sign out</button></p>
    </>
  );
}

export default function Login({ onPassword, note }) {
  const [password, setPassword] = useState("");
  return (
    <Section title="Admin panel">
      <form className="panel narrow" onSubmit={(e) => { e.preventDefault(); onPassword(password); }}>
        <label>Admin password<input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        <button className="button">Sign in</button>
        <p className="note" role="status">{note}</p>
      </form>
    </Section>
  );
}
