import { Cards, Section } from "../ui.jsx";

// the extra pages of a business (doctors, menu, patient guide and so on), written in content.json
export default function Page({ page, main }) {
  return (
    <>
      <Section title={page.title} lead={page.lead} />
      {page.sections.map((s, i) => (
        <Section key={i} title={s.title} tint={i % 2 === 0}>
          {s.text && <div className="prose"><p>{s.text}</p></div>}
          {s.items.length > 0 && <Cards items={s.items} />}
        </Section>
      ))}
      {main && <Section><p className="center"><a className="button" href={`#/${main[0]}`}>{main[1]}</a></p></Section>}
    </>
  );
}
