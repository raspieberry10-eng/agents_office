import { useEffect, useState } from "react";
import config from "../config.json";
import { address, send } from "../api.js";
import { Section } from "../ui.jsx";
import { forgetToken, saveToken, token } from "../token.js";

// a visitor's own account: sign up, sign in and see their bookings or orders
export default function MyAccount() {
  const [me, setMe] = useState(null);
  const [joining, setJoining] = useState(false);
  const [note, setNote] = useState("");
  const load = () => send(address("account"), { action: "me", token: token() }).then(setMe).catch(forgetToken);
  useEffect(() => { if (token()) load(); }, []);

  async function submit(event) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.target));
    setNote("Please wait...");
    try {
      const answer = await send(address("account"), { action: joining ? "signup" : "login", ...fields });
      saveToken(answer.token);
      setNote("");
      await load();
    } catch (error) {
      setNote(error.message);
    }
  }
  async function signOut() {
    await send(address("account"), { action: "logout", token: token() }).catch(() => {});
    forgetToken();
    setMe(null);
  }
  const what = config.mode === "shop" ? "orders" : "bookings";

  if (me) return (
    <Section title={`Hello, ${me.name}`} lead={`Your ${what}, made while signed in`}>
      <div className="rows">
        {me.list.map((row) => (
          <div className="row" key={row.id}>
            <div>
              <small>{new Date(row.created).toLocaleString()} - {row.what}</small>
              {Object.entries(row.data).map(([k, v]) => <div key={k}><b>{k}:</b> {String(v)}</div>)}
            </div>
            <strong>{row.status}</strong>
          </div>
        ))}
        {!me.list.length && <p className="center">No {what} yet.</p>}
      </div>
      <p className="center"><button className="mini" onClick={signOut}>Sign out</button></p>
    </Section>
  );
  return (
    <Section title={joining ? "Create your account" : "Sign in"} lead={`See your ${what} and their status`}>
      <form className="panel narrow" onSubmit={submit}>
        {joining && <label>Your name<input name="name" required maxLength={80} /></label>}
        <label>Email<input name="email" type="email" required maxLength={120} /></label>
        <label>Password<input name="password" type="password" required minLength={8} autoComplete={joining ? "new-password" : "current-password"} /></label>
        <button className="button">{joining ? "Create account" : "Sign in"}</button>
        <p className="note" role="status">{note}</p>
      </form>
      <p className="center">
        <button className="mini" onClick={() => { setJoining(!joining); setNote(""); }}>
          {joining ? "I already have an account" : "Create a new account"}
        </button>
      </p>
    </Section>
  );
}
