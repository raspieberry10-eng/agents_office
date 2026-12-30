// What came in through all built websites during the last 24 hours, for the daily email.
import { internalQuery } from "./_generated/server";

export const day = internalQuery({
  args: {},
  handler: async (ctx) => {
    const since = Date.now() - 24 * 60 * 60 * 1000;
    const sites = await ctx.db.query("sites").order("desc").take(100);
    const lines: string[] = [];
    let total = 0;
    for (const site of sites) {
      const orders = (await ctx.db.query("submissions").withIndex("by_slug", (q) => q.eq("slug", site.slug))
        .order("desc").take(200)).filter((r) => r._creationTime > since).length;
      // only what visitors sent: the rows of the Owner's own lists (catalogs) do not count
      const requests: string[] = site.schema
        ? (JSON.parse(site.schema) as { collections: { name: string; kind: string }[] }).collections
          .filter((c) => c.kind === "request").map((c) => c.name)
        : [];
      let bookings = 0;
      for (const name of requests) {
        bookings += (await ctx.db.query("records").withIndex("by_slug", (q) => q.eq("slug", site.slug).eq("collection", name))
          .order("desc").take(200)).filter((r) => r._creationTime > since).length;
      }
      if (orders + bookings) lines.push(`${site.goal}: ${orders + bookings} new`);
      total += orders + bookings;
    }
    return { total, websites: sites.length, lines };
  },
});
