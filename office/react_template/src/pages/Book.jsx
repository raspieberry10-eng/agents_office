import { useEffect, useState } from "react";
import config from "../config.json";
import { get, send } from "../api.js";
import { Field, Section } from "../ui.jsx";
import content from "../content.json";
import { token } from "../token.js";

const api = (name) => `${config.api}/api/${config.slug}/${name}`;

// the visitor's own today, as a date box wants it
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

function RequestForm({ collection, lists }) {
  const booking = /appoint|book|reserv/i.test(`${collection.name} ${collection.label}`);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    const form = event.target;
    setBusy(true);
    setNote("Sending...");
    try {
      const account = content.online ? { _token: token() } : {};
      await send(api(collection.name), { ...Object.fromEntries(new FormData(form)), ...account });
      form.reset();
      setNote("Thank you, we received it.");
    } catch (error) {
      setNote(`Sorry: ${error.message}`);
    }
    setBusy(false);
  }
  return (
    <form className="panel narrow" onSubmit={submit}>
      <h3>{collection.label}</h3>
      {collection.fields.map((f) => <Field key={f.name} field={f} lists={lists} min={booking ? today() : undefined} />)}
      <button className="button" disabled={busy}>Send</button>
      <p className="note" role="status">{note}</p>
    </form>
  );
}

export default function Book() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    (async () => {
      const schema = await get(api("schema"));
      const lists = {};
      for (const c of schema.collections.filter((c) => c.kind === "catalog")) lists[c.name] = await get(api(c.name));
      setData({ schema, lists });
    })().catch((e) => setError(e.message));
  }, []);
  if (error) return <Section><p className="center">{error}</p></Section>;
  if (!data) return <Section><p className="center">Loading...</p></Section>;
  const { schema, lists } = data;
  return (
    <>
      {schema.collections.filter((c) => c.kind === "catalog").map((c) => (
        <Section key={c.name} title={c.label}>
          <div className="grid">
            {lists[c.name].map((row) => (
              <article className="card" key={row.id || row.data.name}>
                <span className="initial">{row.data.name.charAt(0).toUpperCase()}</span>
                <h3>{row.data.name}</h3>
                {c.fields.slice(1).map((f) => row.data[f.name] &&
                  <p key={f.name}>{f.type === "textarea" ? "" : `${f.label}: `}{row.data[f.name]}</p>)}
                <button className="button small" onClick={() => document.querySelector("form.panel")?.scrollIntoView({ behavior: "smooth" })}>{config.link}</button>
              </article>
            ))}
            {!lists[c.name].length && <p>Nothing here yet.</p>}
          </div>
        </Section>
      ))}
      {schema.collections.filter((c) => c.kind === "request").map((c) => (
        <Section key={c.name} tint><RequestForm collection={c} lists={lists} /></Section>
      ))}
    </>
  );
}
