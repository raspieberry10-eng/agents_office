// The backend of the built websites: GET /site/<slug> serves a page, POST /submit/<slug> saves its form.
import { httpRouter } from "convex/server";
import { httpAction } from "./_generated/server";
import { internal } from "./_generated/api";

const http = httpRouter();
const last = (request: Request) => new URL(request.url).pathname.split("/").pop() ?? "";

http.route({
  pathPrefix: "/site/",
  method: "GET",
  handler: httpAction(async (ctx, request) => {
    const html = await ctx.runQuery(internal.sites.page, { slug: last(request) });
    if (html === null) return new Response("Not found", { status: 404 });
    return new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } });
  }),
});

http.route({
  pathPrefix: "/submit/",
  method: "POST",
  handler: httpAction(async (ctx, request) => {
    // the full projects are hosted on Vercel, so their forms post from another address
    const open = { "Access-Control-Allow-Origin": "*" };
    const body = await request.text();
    if (body.length > 4000) return new Response("Too large", { status: 413 });
    let data: unknown;
    try {
      data = JSON.parse(body);
    } catch {
      return new Response("Bad request", { status: 400 });
    }
    if (typeof data !== "object" || data === null || Array.isArray(data)) {
      return new Response("Bad request", { status: 400 });
    }
    const saved = await ctx.runMutation(internal.sites.submit, { slug: last(request), data: JSON.stringify(data) });
    return new Response(saved ? "ok" : "Not accepted", { status: saved ? 200 : 403, headers: open });
  }),
});

http.route({
  pathPrefix: "/admin/",
  method: "POST",
  handler: httpAction(async (ctx, request) => {
    const open = { "Access-Control-Allow-Origin": "*" };
    let password = "";
    let remove: string | undefined;
    try {
      const body = JSON.parse(await request.text());
      password = String(body.password ?? "").slice(0, 100);
      if (typeof body.remove === "string") remove = body.remove;
    } catch {
      return new Response("Bad request", { status: 400, headers: open });
    }
    const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(password));
    const key = Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
    const orders = await ctx.runMutation(internal.sites.admin, { slug: last(request), key, remove });
    if (orders === null) return new Response("Wrong password", { status: 401, headers: open });
    return Response.json(orders, { headers: open });
  }),
});

http.route({
  pathPrefix: "/products/",
  method: "GET",
  handler: httpAction(async (ctx, request) => {
    const list = await ctx.runQuery(internal.sites.products, { slug: last(request) });
    return Response.json(list, { headers: { "Access-Control-Allow-Origin": "*" } });
  }),
});

http.route({
  pathPrefix: "/manage/",
  method: "POST",
  handler: httpAction(async (ctx, request) => {
    const open = { "Access-Control-Allow-Origin": "*" };
    let body: Record<string, unknown>;
    try {
      body = JSON.parse(await request.text());
    } catch {
      return new Response("Bad request", { status: 400, headers: open });
    }
    const text = (name: string) => (typeof body?.[name] === "string" ? (body[name] as string).slice(0, 400) : undefined);
    const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode((text("password") ?? "").slice(0, 100)));
    const key = Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
    const next = text("action") === "password" ? (text("newPassword") ?? "").slice(0, 100) : undefined;
    if (next !== undefined && next.length < 8) return Response.json({ error: SHORT }, { status: 400, headers: open });
    const newKey = next === undefined ? undefined : await hashed(next);
    const found = await ctx.runMutation(internal.sites.manage, {
      slug: last(request), key, newKey, action: text("action"), id: text("id"), status: text("status"),
      name: text("name"), description: text("description"),
      price: typeof body?.price === "number" ? body.price : undefined,
    });
    if (found === null) return new Response("Wrong password", { status: 401, headers: open });
    return Response.json(found, { headers: open });
  }),
});

// the SHA-256 of a password: only this is stored
async function hashed(password: string) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(password));
  return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
}
const SHORT = "The new password needs at least 8 characters.";

// projects with their own design: GET and POST /api/<slug>/<collection>, POST /apimanage/<slug>
const open = { "Access-Control-Allow-Origin": "*" };
const parts = (request: Request) => new URL(request.url).pathname.split("/").slice(-2);

http.route({
  pathPrefix: "/api/",
  method: "GET",
  handler: httpAction(async (ctx, request) => {
    const [slug, name] = parts(request);
    const found = await ctx.runQuery(internal.api.read, { slug, name });
    if (found === null) return new Response("Not found", { status: 404, headers: open });
    return Response.json(found, { headers: open });
  }),
});

http.route({
  pathPrefix: "/api/",
  method: "POST",
  handler: httpAction(async (ctx, request) => {
    const [slug, name] = parts(request);
    const input = await request.text();
    if (input.length > 4000) return Response.json({ error: "Too large." }, { status: 413, headers: open });
    const { status, error } = await ctx.runMutation(internal.api.submit, { slug, name, input });
    return Response.json({ error }, { status, headers: open });
  }),
});

http.route({
  pathPrefix: "/apimanage/",
  method: "POST",
  handler: httpAction(async (ctx, request) => {
    let password = "";
    let next: string | undefined;
    const text = await request.text();
    try {
      const body = JSON.parse(text);
      password = String(body.password ?? "").slice(0, 100);
      if (body.action === "password") next = String(body.newPassword ?? "").slice(0, 100);
    } catch {
      return Response.json({ error: "Bad request." }, { status: 400, headers: open });
    }
    const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(password));
    const key = Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
    if (next !== undefined && next.length < 8) return Response.json({ error: SHORT }, { status: 400, headers: open });
    const newKey = next === undefined ? undefined : await hashed(next);
    const { status, ...rest } = await ctx.runMutation(internal.api.manage, { slug: last(request), key, body: text, newKey });
    return Response.json(rest, { status, headers: open });
  }),
});

export default http;
