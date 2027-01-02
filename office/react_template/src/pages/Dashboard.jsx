// totals, the last 14 days and a download for the Owner
const day = (time) => new Date(time).toLocaleDateString("en-CA");

function download(rows, name) {
  const keys = [...new Set(rows.flatMap((r) => Object.keys(r.data)))];
  // a leading = + - @ would run as a formula in a spreadsheet
  const cell = (v) => `"${String(v ?? "").replace(/^([=+\-@])/, "'$1").replace(/"/g, '""')}"`;
  const lines = [["received", "status", ...keys], ...rows.map((r) => [day(r.created), r.status, ...keys.map((k) => r.data[k])])];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\ufeff" + lines.map((l) => l.map(cell).join(",")).join("\n")], { type: "text/csv" }));
  link.download = `${name}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

export default function Dashboard({ rows, what, extra = [] }) {
  const days = Array.from({ length: 14 }, (_, i) => day(Date.now() - (13 - i) * 86400000));
  const counts = days.map((d) => rows.filter((r) => day(r.created) === d).length);
  const most = Math.max(1, ...counts);
  const tiles = [[`All ${what}`, rows.length], ["Today", counts[13]], ["New", rows.filter((r) => r.status === "new").length],
    ["Done", rows.filter((r) => r.status === "done").length], ...extra];
  return (
    <>
      <div className="tiles">{tiles.map(([label, n]) => <div className="tile" key={label}><strong>{n}</strong>{label}</div>)}</div>
      <h3>{what} in the last 14 days</h3>
      <div className="chart">
        {days.map((d, i) => (
          <div key={d} title={`${d}: ${counts[i]}`}>
            {counts[i] || ""}<i style={{ height: `${(counts[i] / most) * 75}%` }} />{d.slice(8)}
          </div>
        ))}
      </div>
      <p className="center"><button className="mini" disabled={!rows.length} onClick={() => download(rows, what)}>Download as Excel (CSV)</button></p>
    </>
  );
}
