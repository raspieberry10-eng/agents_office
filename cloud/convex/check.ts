// Functions called by the office are reachable from the internet, so each one checks its secret.
export function check(secret: string) {
  if (!process.env.OFFICE_SECRET || secret !== process.env.OFFICE_SECRET) {
    throw new Error("not allowed");
  }
}
