import { internalMutation, internalQuery, mutation, query } from "./_generated/server";
import { v } from "convex/values";
import { check } from "./check";

const MAX_PER_SITE = 200; // the forms are public, so what they can store is limited

export const publish = mutation({
  args: { secret: v.string(), slug: v.string(), goal: v.string(), html: v.string(), adminKey: v.optional(v.string()) },
  handler: async (ctx, { secret, ...site }) => {
    check(secret);
    await ctx.db.insert("sites", site);
  },
});

export const list = query({
  args: { secret: v.string() },
  handler: async (ctx, args) => {
    check(args.secret);
    const sites = await ctx.db.query("sites").order("desc").take(20);
    return sites.map((s) => ({ slug: s.slug, goal: s.goal, created: s._creationTime }));
  },
});

export const submissions = query({
  args: { secret: v.string(), slug: v.string() },
  handler: async (ctx, args) => {
    check(args.secret);
    const rows = await ctx.db.query("submissions").withIndex("by_slug", (q) => q.eq("slug", args.slug))
      .order("desc").take(MAX_PER_SITE);
    return rows.map((r) => ({ created: r._creationTime, data: r.data }));
  },
});

// the Owner takes a website off the list: its entry and its orders are deleted
export const remove = mutation({
  args: { secret: v.string(), slug: v.string() },
  handler: async (ctx, args) => {
    check(args.secret);
    for (const table of ["submissions", "sites"] as const) {
      const rows = await ctx.db.query(table).withIndex("by_slug", (q) => q.eq("slug", args.slug)).collect();
      for (const row of rows) await ctx.db.delete(row._id);
    }
  },
});

// removes the entry the office's own test sent
export const removeTests = mutation({
  args: { secret: v.string(), slug: v.string() },
  handler: async (ctx, args) => {
    check(args.secret);
    const rows = await ctx.db.query("submissions").withIndex("by_slug", (q) => q.eq("slug", args.slug))
      .take(MAX_PER_SITE);
    let removed = 0;
    for (const row of rows) {
      if (row.data.includes('"_office_test"')) {
        await ctx.db.delete(row._id);
        removed++;
      }
    }
    return removed;
  },
});

export const page = internalQuery({
  args: { slug: v.string() },
  handler: async (ctx, args) => {
    const site = await ctx.db.query("sites").withIndex("by_slug", (q) => q.eq("slug", args.slug)).unique();
    return site?.html ?? null;
  },
});

export const submit = internalMutation({
  args: { slug: v.string(), data: v.string() },
  handler: async (ctx, args) => {
    const site = await ctx.db.query("sites").withIndex("by_slug", (q) => q.eq("slug", args.slug)).unique();
    if (!site) return false;
    const rows = await ctx.db.query("submissions").withIndex("by_slug", (q) => q.eq("slug", args.slug))
      .take(MAX_PER_SITE);
    if (rows.length >= MAX_PER_SITE) return false;
    await ctx.db.insert("submissions", args);
    return true;
  },
});

// a project's admin page: with the right password, remove one order (optional) and list the rest
export const admin = internalMutation({
  args: { slug: v.string(), key: v.string(), remove: v.optional(v.string()) },
  handler: async (ctx, args) => {
    const site = await ctx.db.query("sites").withIndex("by_slug", (q) => q.eq("slug", args.slug)).unique();
    if (!site?.adminKey || site.adminKey !== args.key) return null;
    const list = () => ctx.db.query("submissions").withIndex("by_slug", (q) => q.eq("slug", args.slug))
      .order("desc").take(MAX_PER_SITE);
    const gone = (await list()).find((row) => row._id === args.remove);
    if (gone) await ctx.db.delete(gone._id);
    return (await list()).map((r) => ({ id: r._id, created: r._creationTime, data: r.data }));
  },
});
