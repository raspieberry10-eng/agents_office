// The full page of past runs, so History can open one on any computer. The newest 50 are kept.
import { mutation, query } from "./_generated/server";
import { v } from "convex/values";
import { check } from "./check";

const MOST = 50;

export const save = mutation({
  args: { secret: v.string(), at: v.number(), goal: v.string(), data: v.string() },
  handler: async (ctx, { secret, ...screen }) => {
    check(secret);
    const old = await ctx.db.query("screens").withIndex("by_at", (q) => q.eq("at", screen.at)).unique();
    if (old) await ctx.db.replace(old._id, screen);
    else await ctx.db.insert("screens", screen);
    const all = await ctx.db.query("screens").withIndex("by_at").order("desc").take(MOST + 5);
    for (const extra of all.slice(MOST)) await ctx.db.delete(extra._id);
  },
});

export const list = query({
  args: { secret: v.string() },
  handler: async (ctx, args) => {
    check(args.secret);
    const all = await ctx.db.query("screens").withIndex("by_at").order("desc").take(MOST);
    return all.map(({ at, goal }) => ({ at, goal }));
  },
});

export const get = query({
  args: { secret: v.string(), at: v.number() },
  handler: async (ctx, args) => {
    check(args.secret);
    const found = await ctx.db.query("screens").withIndex("by_at", (q) => q.eq("at", args.at)).unique();
    return found ? found.data : null;
  },
});
