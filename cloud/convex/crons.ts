// Scheduled work: a summary for the Owner every evening (16:00 UTC is 9 PM in Pakistan).
import { cronJobs } from "convex/server";
import { internal } from "./_generated/api";

const crons = cronJobs();
crons.daily("daily summary", { hourUTC: 16, minuteUTC: 0 }, internal.email.daily, {});
export default crons;
