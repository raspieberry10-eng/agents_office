import { useState } from "react";
import { address, send } from "../api.js";
import { Section } from "../ui.jsx";
import Login, { Account } from "./Login.jsx";
import Dashboard from "./Dashboard.jsx";
import Website from "./Website.jsx";
import content from "../content.json";

export default function ShopAdmin() {
  const [data, setData] = useState(null);
  const [password, setPassword] = useState("");
  const [note, setNote] = useState("");
  const [word, setWord] = useState("");
  const [editing, setEditing] = useState(null);
  const [tab, setTab] = useState("Dashboard");

  async function call(change, secret = password) {
    try {
      setData(await send(address("manage"), { password: secret, ...change }));
      setPassword(secret);
      setNote("");
      return true;
    } catch (error) {
      setNote(error.message);
      return false;
    }
  }
  if (!data) return <Login onPassword={(p) => call({}, p)} note={note} />;

  async function changePassword(next) {
    const ok = await call({ action: "password", newPassword: next });
    if (ok) setPassword(next);
    return ok;
  }
  const signOut = () => { setData(null); setPassword(""); setNote(""); };

  const orders = data.orders.map((o) => ({ ...o, fields: JSON.parse(o.data) }))
    .filter((o) => (o.status + " " + Object.values(o.fields).join(" ")).toLowerCase().includes(word.toLowerCase()));

  async function save(event) {
    event.preventDefault();
    const form = event.target, fields = Object.fromEntries(new FormData(form));
    const ok = await call({ action: "saveProduct", id: editing?.id, name: fields.name,
      price: Number(fields.price) || 0, description: fields.description });
    if (ok) {
      form.reset();
      setEditing(null);
    }
  }

  return (
    <Section title="Admin panel">
      <p className="note" role="status">{note}</p>
      <div className="tabs">
        {["Dashboard", "Orders", "Products", ...(content.online ? ["Website"] : []), "Account"].map((name) => (
          <button key={name} className={tab === name ? "on" : ""} onClick={() => setTab(name)}>{name}</button>
        ))}
      </div>
      {tab === "Dashboard" && (
        <Dashboard what="orders" extra={[["Products", data.products.length]]}
          rows={data.orders.map((o) => ({ ...o, data: JSON.parse(o.data) }))} />
      )}
      {tab === "Website" && <Website password={password} />}
      {tab === "Orders" && (<>
      <input placeholder="Search orders" value={word} onChange={(e) => setWord(e.target.value)} />
      <div className="rows">
        {orders.map((o) => (
          <div className="row" key={o.id}>
            <div>
              <small>{new Date(o.created).toLocaleString()}</small>
              {Object.entries(o.fields).map(([k, v]) => <div key={k}><b>{k}:</b> {String(v)}</div>)}
            </div>
            <div className="rowactions">
              <select value={o.status} onChange={(e) => call({ action: "status", id: o.id, status: e.target.value })}>
                {["new", "sent", "done"].map((s) => <option key={s}>{s}</option>)}
              </select>
              <button className="mini" onClick={() => window.confirm("Delete this order?") && call({ action: "deleteOrder", id: o.id })}>Delete</button>
            </div>
          </div>
        ))}
        {!orders.length && <p>No orders yet.</p>}
      </div>
      </>)}
      {tab === "Products" && (<>
      <div className="rows">
        {data.products.map((p) => (
          <div className="row" key={p.id}>
            <div>{p.name} - {p.price > 0 ? `Rs ${p.price}` : "price on request"}</div>
            <div className="rowactions">
              <button className="mini" onClick={() => setEditing(p)}>Edit</button>
              <button className="mini" onClick={() => window.confirm(`Delete ${p.name}?`) && call({ action: "deleteProduct", id: p.id })}>Delete</button>
            </div>
          </div>
        ))}
      </div>
      <form className="panel narrow" key={editing?.id || "new"} onSubmit={save}>
        <label>Product name<input name="name" required defaultValue={editing?.name || ""} /></label>
        <label>Price in Rs (0 = on request)<input name="price" type="number" min="0" defaultValue={editing?.price ?? ""} /></label>
        <label>Description<textarea name="description" defaultValue={editing?.description || ""} /></label>
        <button className="button">Save product</button>
      </form>
      </>)}
      {tab === "Account" && <Account onChange={changePassword} onSignOut={signOut} />}
    </Section>
  );
}
