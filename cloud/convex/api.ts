// The backend of projects that have their own design: the Developer agent decides which collections and fields a
// project needs, and these functions serve and check exactly those. A "catalog" is filled by the Owner and shown to
// visitors; a "request" is sent by visitors and handled by the Owner.
import { internalMutation, internalQuery, MutationCtx, QueryCtx } from "./_generated/server";
import { v } from "convex/values";
import { internal } from "./_generated/api";
import { confirm, EMAIL } from "./confirm";

const MAX_ROWS = 200;
const BOOKING = /appoint|book|reserv/i;
const RESOURCE = /doctor|dentist|table|car|vehicle|room|trainer|coach|teacher|stylist|barber|lawyer|staff|court/i;
type Field = { name: string; label: string; type: string; required?: boolean; options?: string[]; from?: string };
type Collection = { name: string; label: string; kind: "catalog" | "request"; fields: Field[] };

async function find(ctx: QueryCtx | MutationCtx, slug: string) {
  const site = await ctx.db.query("sites").withIndex("by_slug", (q) => q.eq("slug", slug)).unique();
  if (!site?.schema) return null;
  return { site, collections: (JSON.parse(site.schema) as { collections: Collection[] }).collections };
}

const rows = (ctx: QueryCtx | MutationCtx, slug: string, collection: string) =>
  ctx.db.query("records").withIndex("by_slug", (q) => q.eq("slug", slug).eq("collection", collection))
    .order("desc").take(MAX_ROWS);

const show = (r: { _id: string; _creationTime: number; data: string; status?: string }) =>
  ({ id: r._id, created: r._creationTime, data: JSON.parse(r.data), status: r.status ?? "new" });

// keeps only the fields of the design; returns the cleaned data, or a message saying what is wrong
function clean(collection: Collection, input: unknown): { data: Record<string, string> } | { error: string } {
  if (typeof input !== "object" || input === null || Array.isArray(input)) return { error: "Send an object." };
  const data: Record<string, string> = {};
  for (const field of collection.fields) {
    const value = String((input as Record<string, unknown>)[field.name] ?? "").trim().slice(0, 500);
    if (!value) {
      if (field.required) return { error: `${field.label} is required.` };
      continue;
    }
    if (field.type === "number" && !Number.isFinite(Number(value))) return { error: `${field.label} must be a number.` };
    if (field.type === "date" && !/^\d{4}-\d{2}-\d{2}$/.test(value)) return { error: `${field.label} must be a date.` };
    if (field.type === "email" && !EMAIL.test(value)) return { error: `${field.label} is not a valid email.` };
    if (field.type === "choice" && !field.options?.includes(value)) return { error: `${field.label}: pick a listed option.` };
    data[field.name] = value;
  }
  return { data };
}

export const read = internalQuery({
  args: { slug: v.string(), name: v.string() },
  handler: async (ctx, args) => {
    const found = await find(ctx, args.slug);
    if (!found) return null;
    if (args.name === "schema") return { collections: found.collections };
    // only catalogs are public: what visitors send stays private
    const collection = found.collections.find((c) => c.name === args.name && c.kind === "catalog");
    if (!collection) return null;
    return (await rows(ctx, args.slug, collection.name)).map(show).reverse();
  },
});

export const submit = internalMutation({
  args: { slug: v.string(), name: v.string(), input: v.string() },
  handler: async (ctx, args) => {
    const found = await find(ctx, args.slug);
    const collection = found?.collections.find((c) => c.name === args.name && c.kind === "request");
    if (!collection) return { status: 404, error: "Not found." };
    let input: unknown;
    try {
      input = JSON.parse(args.input);
    } catch {
      return { status: 400, error: "Bad request." };
    }
    const result = clean(collection, input);
    if ("error" in result) return { status: 400, error: result.error };
    const taken = await rows(ctx, args.slug, collection.name);
    if (taken.length >= MAX_ROWS) return { status: 403, error: "Not accepted." };
    // a booking blocks its time: the same date and time (and the same doctor, table, car...) cannot be booked twice
    const date = collection.fields.find((f) => f.type === "date");
    const time = collection.fields.find((f) => f.type === "time");
    // who or what is taken: the doctor, table or car if the form has one, otherwise every list on the form
    const refs = collection.fields.filter((f) => f.type === "ref");
    const held = refs.filter((f) => RESOURCE.test(`${f.name} ${f.from}`));
    const same = [date, time, ...(held.length ? held : refs)].map((f) => f?.name ?? "");
    const named = BOOKING.test(`${collection.name} ${collection.label}`);
    const booking = same.length > 2 || named;
    // no bookings for a day that has passed (12 hours of room, so that "today" works in every time zone)
    const earliest = new Date(Date.now() - 12 * 60 * 60 * 1000).toISOString().slice(0, 10);
    if (named && date && result.data[date.name] && result.data[date.name] < earliest) {
      return { status: 400, error: "That date has passed. Please choose another." };
    }
    if (date && time && booking && taken.some((r) => r.status !== "cancelled" &&
        same.every((name) => JSON.parse(r.data)[name] === result.data[name]))) {
      return { status: 409, error: "That time is already booked. Please choose another." };
    }
    const data = JSON.stringify(result.data);
    await ctx.db.insert("records", { slug: args.slug, collection: collection.name, data });
    await ctx.scheduler.runAfter(0, internal.email.notify, { slug: args.slug, what: collection.label, data });
    await confirm(ctx, collection.label, result.data);
    return { status: 200 };
  },
});

export const manage = internalMutation({
  args: { slug: v.string(), key: v.string(), body: v.string(), newKey: v.optional(v.string()) },
  handler: async (ctx, args) => {
    const found = await find(ctx, args.slug);
    if (!found?.site.adminKey || found.site.adminKey !== args.key) return { status: 401, error: "Wrong password." };
    const body = JSON.parse(args.body) as { action?: string; collection?: string; id?: string; status?: string; data?: unknown };
    if (args.newKey) await ctx.db.patch(found.site._id, { adminKey: args.newKey });
    const collection = found.collections.find((c) => c.name === body.collection);
    if (body.action && collection) {
      // the row is looked up among this website's own rows, so one website cannot change another's
      const row = (await rows(ctx, args.slug, collection.name)).find((r) => r._id === body.id);
      if (body.action === "delete" && row) await ctx.db.delete(row._id);
      if (body.action === "status" && row && ["new", "confirmed", "done", "cancelled"].includes(body.status ?? "")) {
        await ctx.db.patch(row._id, { status: body.status });
      }
      if (body.action === "save" && collection.kind === "catalog") {
        const result = clean(collection, body.data);
        if ("error" in result) return { status: 400, error: result.error };
        const data = JSON.stringify(result.data);
        if (row) await ctx.db.patch(row._id, { data });
        else if ((await rows(ctx, args.slug, collection.name)).length < MAX_ROWS) {
          await ctx.db.insert("records", { slug: args.slug, collection: collection.name, data });
        }
      }
    }
    const records: Record<string, ReturnType<typeof show>[]> = {};
    for (const c of found.collections) records[c.name] = (await rows(ctx, args.slug, c.name)).map(show);
    return { status: 200, collections: found.collections, records };
  },
});
