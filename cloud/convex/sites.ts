import { internalMutation, internalQuery, mutation, query } from "./_generated/server";
import { v } from "convex/values";
import { internal } from "./_generated/api";
import { confirm } from "./confirm";
import { check } from "./check";

const MAX_PER_SITE = 200; // the forms are public, so what they can store is limited

export const publish = mutation({
  args: { secret: v.string(), slug: v.string(), goal: v.string(), html: v.string(), adminKey: v.optional(v.string()),
    products: v.optional(v.array(v.object({ name: v.string(), price: v.number(), description: v.string() }))),
    schema: v.optional(v.string()), records: v.optional(v.array(v.object({ collection: v.string(), data: v.string() }))) },
  handler: async (ctx, { secret, products, records, ...site }) => {
    check(secret);
    await ctx.db.insert("sites", site);
    for (const item of products ?? []) await ctx.db.insert("products", { slug: site.slug, ...item });
    for (const item of records ?? []) await ctx.db.insert("records", { slug: site.slug, ...item });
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
    for (const table of ["submissions", "products", "records", "sites"] as const) {
      const rows = await ctx.db.query(table).withIndex("by_slug", (q) => q.eq("slug", args.slug)).collect();
      for (const row of rows) await ctx.db.delete(row._id);
    }
  },
});

// the Owner of the office gives a website a new admin password when the old one is lost
export const resetPassword = mutation({
  args: { secret: v.string(), slug: v.string(), adminKey: v.string() },
  handler: async (ctx, args) => {
    check(args.secret);
    const site = await ctx.db.query("sites").withIndex("by_slug", (q) => q.eq("slug", args.slug)).unique();
    if (!site?.adminKey) return false; // a plain page has no admin panel
    await ctx.db.patch(site._id, { adminKey: args.adminKey });
    return true;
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
    await ctx.scheduler.runAfter(0, internal.email.notify, { slug: args.slug, what: "order", data: args.data });
    await confirm(ctx, "order", JSON.parse(args.data));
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

const MAX_PRODUCTS = 100;

export const products = internalQuery({
  args: { slug: v.string() },
  handler: async (ctx, args) => {
    const rows = await ctx.db.query("products").withIndex("by_slug", (q) => q.eq("slug", args.slug)).take(MAX_PRODUCTS);
    return rows.map((p) => ({ id: p._id, name: p.name, price: p.price, description: p.description }));
  },
});

// the admin panel of a project: one change (optional), then all orders and products of that website
export const manage = internalMutation({
  args: {
    slug: v.string(), key: v.string(), action: v.optional(v.string()), id: v.optional(v.string()),
    status: v.optional(v.string()), name: v.optional(v.string()), price: v.optional(v.number()),
    description: v.optional(v.string()), newKey: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const site = await ctx.db.query("sites").withIndex("by_slug", (q) => q.eq("slug", args.slug)).unique();
    if (!site?.adminKey || site.adminKey !== args.key) return null;
    if (args.newKey) await ctx.db.patch(site._id, { adminKey: args.newKey });
    const orders = () => ctx.db.query("submissions").withIndex("by_slug", (q) => q.eq("slug", args.slug))
      .order("desc").take(MAX_PER_SITE);
    const items = () => ctx.db.query("products").withIndex("by_slug", (q) => q.eq("slug", args.slug)).take(MAX_PRODUCTS);
    // ids are looked up among this website's own rows, so one website cannot change another's
    const order = (await orders()).find((row) => row._id === args.id);
    const product = (await items()).find((row) => row._id === args.id);
    if (args.action === "status" && order && ["new", "sent", "done"].includes(args.status ?? "")) {
      await ctx.db.patch(order._id, { status: args.status });
    }
    if (args.action === "deleteOrder" && order) await ctx.db.delete(order._id);
    if (args.action === "deleteProduct" && product) await ctx.db.delete(product._id);
    if (args.action === "saveProduct" && args.name?.trim()) {
      const fields = {
        name: args.name.trim().slice(0, 80), price: Math.max(0, args.price ?? 0),
        description: (args.description ?? "").slice(0, 300),
      };
      if (product) await ctx.db.patch(product._id, fields);
      else if ((await items()).length < MAX_PRODUCTS) await ctx.db.insert("products", { slug: args.slug, ...fields });
    }
    return {
      orders: (await orders()).map((r) => ({ id: r._id, created: r._creationTime, data: r.data, status: r.status ?? "new" })),
      products: (await items()).map((p) => ({ id: p._id, name: p.name, price: p.price, description: p.description })),
    };
  },
});
