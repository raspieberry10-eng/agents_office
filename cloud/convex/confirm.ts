// A short confirmation to a visitor who left an email address. The forms are public, so to stop them being used
// to send spam: the text is fixed (nothing the visitor typed is in it), one mail per address per day, and at most
// 30 a day in total.
import { MutationCtx } from "./_generated/server";
import { internal } from "./_generated/api";

const DAY = 24 * 60 * 60 * 1000;
export const EMAIL = /^[^\s@<>,;]{1,64}@[^\s@<>,;]{1,120}\.[a-z]{2,}$/i;

// "Add to Google Calendar" for a booking with a date and a time; nothing for other records
export function calendarLink(title: string, data: Record<string, unknown>) {
  const values = Object.values(data).map(String);
  const date = values.find((v) => /^\d{4}-\d{2}-\d{2}$/.test(v));
  const time = values.find((v) => /^\d{2}:\d{2}$/.test(v));
  if (!date || !time) return "";
  const start = `${date.replace(/-/g, "")}T${time.replace(":", "")}00`;
  return `https://calendar.google.com/calendar/render?action=TEMPLATE&text=${encodeURIComponent(title)}` +
    `&dates=${start}/${start}&ctz=Asia/Karachi`;
}

export async function confirm(ctx: MutationCtx, what: string, data: Record<string, unknown>) {
  const to = String(data.email ?? "").trim().toLowerCase();
  if (!EMAIL.test(to)) return;
  const recent = (await ctx.db.query("mails").order("desc").take(30)).filter((m) => m._creationTime > Date.now() - DAY);
  if (recent.length >= 30 || recent.some((m) => m.to === to)) return;
  await ctx.db.insert("mails", { to });
  await ctx.scheduler.runAfter(0, internal.email.receipt, { to, what, calendar: calendarLink(what, data) });
}
