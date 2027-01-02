import { mutation, query } from "./_generated/server";
import { v } from "convex/values";
import { check } from "./check";

const run = v.object({
  key: v.string(),
  created: v.string(),
  goal: v.string(),
  status: v.string(),
  report: v.string(),
  done: v.number(),
  total: v.number(),
});
const event = v.object({ created: v.string(), actor: v.string(), action: v.string(), detail: v.string() });

export const save = mutation({
  args: { secret: v.string(), run, activity: v.array(event) },
  handler: async (ctx, args) => {
    check(args.secret);
    const old = await ctx.db.query("runs").withIndex("by_key", (q) => q.eq("key", args.run.key)).unique();
    if (old) await ctx.db.replace(old._id, args.run);
    else await ctx.db.insert("runs", args.run);
    for (const item of args.activity) await ctx.db.insert("activity", item);
  },
});

export const list = query({
  args: { secret: v.string() },
  handler: async (ctx, args) => {
    check(args.secret);
    return {
      runs: await ctx.db.query("runs").withIndex("by_created").order("desc").take(20),
      activity: await ctx.db.query("activity").withIndex("by_created").order("desc").take(60),
    };
  },
});

export const clear = mutation({
  args: { secret: v.string() },
  handler: async (ctx, args) => {
    check(args.secret);
    for (const row of await ctx.db.query("runs").collect()) await ctx.db.delete(row._id);
    for (const row of await ctx.db.query("activity").collect()) await ctx.db.delete(row._id);
    for (const row of await ctx.db.query("screens").collect()) await ctx.db.delete(row._id);
  },
});
