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
    return new Response(saved ? "ok" : "Not accepted", { status: saved ? 200 : 403 });
  }),
});

export default http;
