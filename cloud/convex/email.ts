// Tells the Owner by email that a visitor sent something through a built website.
import { internalAction } from "./_generated/server";
import { v } from "convex/values";

export const notify = internalAction({
  args: { slug: v.string(), what: v.string(), data: v.string() },
  handler: async (_ctx, args) => {
    const key = process.env.BREVO_API_KEY;
    const sender = process.env.BREVO_SENDER_EMAIL;
    if (!key || !sender) return;
    const lines = Object.entries(JSON.parse(args.data) as Record<string, unknown>)
      .map(([name, value]) => `${name.slice(0, 60)}: ${String(value).slice(0, 500)}`);
    const reply = await fetch("https://api.brevo.com/v3/smtp/email", {
      method: "POST",
      headers: { "api-key": key, "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        sender: { email: sender, name: "Agentic Office" },
        to: [{ email: process.env.OWNER_EMAIL || sender }],
        subject: `New ${args.what.slice(0, 60)} on ${args.slug}`,
        textContent: lines.join("\n").slice(0, 4000), // plain text: what visitors type is never run as HTML
      }),
    });
    if (!reply.ok) console.error("Brevo email failed:", reply.status, await reply.text());
  },
});
