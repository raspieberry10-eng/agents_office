// Emails through Brevo: the Owner hears about every new order or booking, the visitor gets a short confirmation.
import { internalAction } from "./_generated/server";
import { v } from "convex/values";
import { internal } from "./_generated/api";
import { calendarLink } from "./confirm";

async function send(to: string | undefined, subject: string, text: string) {
  const key = process.env.BREVO_API_KEY;
  const sender = process.env.BREVO_SENDER_EMAIL;
  if (!key || !sender) return;
  const reply = await fetch("https://api.brevo.com/v3/smtp/email", {
    method: "POST",
    headers: { "api-key": key, "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({
      sender: { email: sender, name: "Agentic Office" },
      to: [{ email: to || process.env.OWNER_EMAIL || sender }],
      subject: subject.slice(0, 150),
      textContent: text.slice(0, 4000), // plain text: what visitors type is never run as HTML
    }),
  });
  if (!reply.ok) console.error("Brevo email failed:", reply.status, await reply.text());
}

export const notify = internalAction({
  args: { slug: v.string(), what: v.string(), data: v.string() },
  handler: async (_ctx, args) => {
    const fields = JSON.parse(args.data) as Record<string, unknown>;
    const lines = Object.entries(fields).map(([name, value]) => `${name.slice(0, 60)}: ${String(value).slice(0, 500)}`);
    const calendar = calendarLink(args.what, fields);
    if (calendar) lines.push("", `Add to Google Calendar: ${calendar}`);
    await send(undefined, `New ${args.what.slice(0, 60)} on ${args.slug}`, lines.join("\n"));
  },
});

export const receipt = internalAction({
  args: { to: v.string(), what: v.string(), calendar: v.string() },
  handler: async (_ctx, args) => {
    const more = args.calendar ? `\n\nAdd it to your Google Calendar: ${args.calendar}` : "";
    await send(args.to, "We received your request",
      `Thank you. We received your request (${args.what.slice(0, 60)}) and will contact you.${more}\n\n` +
      "If you did not send it, you can ignore this email.");
  },
});

export const daily = internalAction({
  args: {},
  handler: async (ctx) => {
    const day: { total: number; websites: number; lines: string[] } = await ctx.runQuery(internal.summary.day, {});
    if (!day.websites) return;
    await send(undefined, `Daily summary: ${day.total} new order(s) or booking(s)`,
      `Websites: ${day.websites}\nNew in the last 24 hours: ${day.total}\n\n${day.lines.join("\n") || "Nothing new today."}`);
  },
});
