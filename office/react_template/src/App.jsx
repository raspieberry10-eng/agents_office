import { useEffect, useState } from "react";
import content from "./content.json";
import config from "./config.json";
import Home from "./pages/Home.jsx";
import About from "./pages/About.jsx";
import Services from "./pages/Services.jsx";
import Contact from "./pages/Contact.jsx";
import Book from "./pages/Book.jsx";
import Shop from "./pages/Shop.jsx";
import Admin from "./pages/Admin.jsx";
import ShopAdmin from "./pages/ShopAdmin.jsx";
import Page from "./pages/Page.jsx";
import MyAccount from "./pages/MyAccount.jsx";

// the page is chosen from the address: #/about, #/shop and so on
function useRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, "");
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const change = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  return route;
}

const main = config.mode === "shop" ? ["shop", "Shop"] : config.mode === "own" ? ["book", config.link] : null;

export default function App() {
  const route = useRoute();
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [route]);
  const pages = {
    "": <Home main={main} />, about: <About />, services: <Services main={main} />, contact: <Contact main={main} />,
    ...(config.mode === "shop" ? { shop: <Shop />, admin: <ShopAdmin /> } : {}),
    ...(config.mode === "own" ? { book: <Book />, admin: <Admin /> } : {}),
  };
  const more = content.pages || [];
  for (const page of more) pages[page.slug] = <Page page={page} main={main} />;
  const images = content.images || {};
  const gallery = Object.keys(images).filter((name) => name.startsWith("photo")).sort();
  const info = Object.entries(content.info || {}).filter(([, value]) => value);
  const account = content.online && config.mode !== "none";
  if (account) pages.account = <MyAccount />;
  const links = [["", "Home"], ["about", "About"], ["services", "Services"], ["contact", "Contact"]];
  return (
    <div className={`theme-${content.theme} look-${content.look || "classic"} hero-${content.layout?.hero || "center"} cards-${content.layout?.cards || "grid"}`}>
      <header className="bar">
        <a className="brand" href="#/">{images.logo && <img className="logo" src={images.logo} alt="" />}{content.brand}</a>
        <button className="burger" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}>&#9776;</button>
        <nav className={open ? "open" : ""}>
          {links.map(([path, label]) => (
            <a key={path} href={`#/${path}`} className={route === path ? "active" : ""}>{label}</a>
          ))}
          {more.length > 0 && (
            <details className="more" key={route}>
              <summary>More</summary>
              <div>{more.map((p) => <a key={p.slug} href={`#/${p.slug}`}>{p.menu}</a>)}</div>
            </details>
          )}
          {account && <a href="#/account" className={route === "account" ? "active" : ""}>My account</a>}
          {main && <a className="button small" href={`#/${main[0]}`}>{main[1]}</a>}
        </nav>
      </header>
      <main key={route}>
        {route === "" && images.hero && <img className="banner" src={images.hero} alt={content.brand} />}
        {pages[route] || pages[""]}
        {route === "" && gallery.length > 0 && (
          <section className="band"><div className="wrap">
            <h2>Gallery</h2>
            <div className="gallery">{gallery.map((name) => <img key={name} src={images[name]} alt={content.brand} />)}</div>
          </div></section>
        )}
      </main>
      <footer>
        <strong>{content.brand}</strong>
        <p>{content.tagline}</p>
        {info.length > 0 && <p className="info">{info.map(([key, value]) => <span key={key}>{value}</span>)}</p>}
        {config.mode !== "none" && <a href="#/admin">Owner sign in</a>}
      </footer>
    </div>
  );
}
