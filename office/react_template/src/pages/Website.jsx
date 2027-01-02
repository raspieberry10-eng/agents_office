import { useState } from "react";
import content from "../content.json";
import { address, send } from "../api.js";

const PHOTOS = [["logo", "Logo"], ["hero", "Main photo"], ["photo1", "Gallery 1"], ["photo2", "Gallery 2"],
  ["photo3", "Gallery 3"], ["photo4", "Gallery 4"], ["photo5", "Gallery 5"], ["photo6", "Gallery 6"]];

// makes a photo small enough to keep: resized here, before it is sent
async function shrink(file, name) {
  const image = await createImageBitmap(file);
  let side = name === "logo" ? 400 : 1200, quality = 0.85, data = "";
  do {
    const scale = Math.min(1, side / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    data = canvas.toDataURL(name === "logo" ? "image/png" : "image/jpeg", quality);
    side *= 0.8;
    quality -= 0.08;
  } while (data.length > 400000);
  return data;
}

// the Owner changes the words and photos of the website without any code
export default function Website({ password }) {
  const [images, setImages] = useState(content.images || {});
  const [note, setNote] = useState("");
  const now = {
    brand: content.brand, tagline: content.tagline, notice: content.notice, heroTitle: content.hero.title,
    heroText: content.hero.text, about: content.about.paragraphs.join("\n\n"), contactText: content.contact.text,
    ...content.info,
  };

  async function call(change, done) {
    setNote("Saving...");
    try {
      const answer = await send(address("extra"), { password, ...change });
      setImages(answer.images);
      setNote(done);
    } catch (error) {
      setNote(error.message);
    }
  }
  async function pick(name, file) {
    if (!file) return;
    try {
      await call({ action: "image", name, data: await shrink(file, name) }, "Photo saved. Reload the page to see it.");
    } catch {
      setNote("That file is not a picture.");
    }
  }
  function save(event) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.target));
    call({ action: "text", data: JSON.stringify(fields) }, "Saved. Reload the page to see it.");
  }
  const box = (name, label, long) => (
    <label>{label}
      {long ? <textarea name={name} defaultValue={now[name] || ""} /> : <input name={name} defaultValue={now[name] || ""} />}
    </label>
  );

  return (
    <>
      <p className="note" role="status">{note}</p>
      <h2>Logo and photos</h2>
      <div className="photos">
        {PHOTOS.map(([name, label]) => (
          <figure key={name}>
            <b>{label}</b>
            {images[name] && <img src={images[name]} alt={label} />}
            <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => pick(name, e.target.files[0])} />
            {images[name] && <button className="mini" onClick={() => call({ action: "removeImage", name }, "Photo removed.")}>Remove</button>}
          </figure>
        ))}
      </div>
      <h2>Website text</h2>
      <form className="panel narrow" onSubmit={save}>
        {box("brand", "Business name")}
        {box("tagline", "Tagline")}
        {box("notice", "Notice at the top of the home page")}
        {box("heroTitle", "Main heading")}
        {box("heroText", "Text under the heading", true)}
        {box("about", "About us", true)}
        {box("contactText", "Contact text")}
        {box("phone", "Phone number")}
        {box("address", "Address")}
        {box("hours", "Opening hours")}
        <button className="button">Save website text</button>
      </form>
    </>
  );
}
