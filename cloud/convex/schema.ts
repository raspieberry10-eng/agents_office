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
  activity: defineTable({
    created: v.string(),
    actor: v.string(),
    action: v.string(),
    detail: v.string(),
  }).index("by_created", ["created"]),
});
