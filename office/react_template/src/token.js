// the sign-in of a visitor, kept in this browser
import config from "./config.json";

const name = `token-${config.slug}`;
export const token = () => localStorage.getItem(name) || "";
export const saveToken = (value) => localStorage.setItem(name, value);
export const forgetToken = () => localStorage.removeItem(name);
