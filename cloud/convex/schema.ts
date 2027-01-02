import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

export default defineSchema({
  runs: defineTable({
    key: v.string(),
    created: v.string(),
    goal: v.string(),
    status: v.string(),
    report: v.string(),
    done: v.number(),
    total: v.number(),
  }).index("by_key", ["key"]).index("by_created", ["created"]),
  // the full page of a run, as the browser showed it (see screens.ts)
  screens: defineTable({ at: v.number(), goal: v.string(), data: v.string() }).index("by_at", ["at"]),
  activity: defineTable({
    created: v.string(),
    actor: v.string(),
    action: v.string(),
    detail: v.string(),
  }).index("by_created", ["created"]),
  // websites built by the Developer agent, and what visitors send through their forms
  // adminKey is the SHA-256 of the password of a project's admin page
  sites: defineTable({ slug: v.string(), goal: v.string(), html: v.string(), adminKey: v.optional(v.string()), schema: v.optional(v.string()) }).index("by_slug", ["slug"]),
  // the rows of projects with their own design (see api.ts)
  mails: defineTable({ to: v.string() }), // confirmations sent to visitors, to limit them
  records: defineTable({ slug: v.string(), collection: v.string(), data: v.string(), status: v.optional(v.string()) })
    .index("by_slug", ["slug", "collection"]),
  submissions: defineTable({ slug: v.string(), data: v.string(), status: v.optional(v.string()) }).index("by_slug", ["slug"]),
  products: defineTable({ slug: v.string(), name: v.string(), price: v.number(), description: v.string() }).index("by_slug", ["slug"]),
});
