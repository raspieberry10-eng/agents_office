import { createRoot } from "react-dom/client";
import content from "./content.json";
import config from "./config.json";
import "./styles.css";
import "./extra.css";

// the Owner's own words and photos, changed in the admin panel, go over the ones the website was built with
async function ownerChanges() {
  try {
    const reply = await fetch(`${config.api}/extra/${config.slug}`, { signal: AbortSignal.timeout(4000) });
    if (!reply.ok) return;
    const { text, images } = await reply.json();
    content.online = true; // this backend has photos, website editing and visitor accounts
    content.images = images;
    content.info = { phone: text.phone, address: text.address, hours: text.hours };
    for (const key of ["brand", "tagline", "notice"]) if (text[key]) content[key] = text[key];
    if (text.heroTitle) content.hero.title = text.heroTitle;
    if (text.heroText) content.hero.text = text.heroText;
    if (text.about) content.about.paragraphs = text.about.split(/\n+/).filter(Boolean);
    if (text.contactText) content.contact.text = text.contactText;
  } catch { /* the website still shows what it was built with */ }
}

ownerChanges().then(() => import("./App.jsx")).then(({ default: App }) => {
  createRoot(document.getElementById("root")).render(<App />);
});
