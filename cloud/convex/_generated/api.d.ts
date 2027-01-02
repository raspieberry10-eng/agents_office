/* eslint-disable */
/**
 * Generated `api` utility.
 *
 * THIS CODE IS AUTOMATICALLY GENERATED.
 *
 * To regenerate, run `npx convex dev`.
 * @module
 */

import type * as api_ from "../api.js";
import type * as check from "../check.js";
import type * as confirm from "../confirm.js";
import type * as crons from "../crons.js";
import type * as email from "../email.js";
import type * as history from "../history.js";
import type * as http from "../http.js";
import type * as screens from "../screens.js";
import type * as sites from "../sites.js";
import type * as summary from "../summary.js";

import type {
  ApiFromModules,
  FilterApi,
  FunctionReference,
} from "convex/server";

declare const fullApi: ApiFromModules<{
  api: typeof api_;
  check: typeof check;
  confirm: typeof confirm;
  crons: typeof crons;
  email: typeof email;
  history: typeof history;
  http: typeof http;
  screens: typeof screens;
  sites: typeof sites;
  summary: typeof summary;
}>;

/**
 * A utility for referencing Convex functions in your app's public API.
 *
 * Usage:
 * ```js
 * const myFunctionReference = api.myModule.myFunction;
 * ```
 */
export declare const api: FilterApi<
  typeof fullApi,
  FunctionReference<any, "public">
>;

/**
 * A utility for referencing Convex functions in your app's internal API.
 *
 * Usage:
 * ```js
 * const myFunctionReference = internal.myModule.myFunction;
 * ```
 */
export declare const internal: FilterApi<
  typeof fullApi,
  FunctionReference<any, "internal">
>;

export declare const components: {};
