// SPDX-License-Identifier: AGPL-3.0-only

/**
 * HTTP access to the backend: typed clients per module (types generated from `contracts/openapi`
 * into `./gen/<module>.ts` by `npm run gen:api`) and error handling for problem details.
 *
 * @packageDocumentation
 */
export {
  ApiError,
  HALEWISE_HEADER,
  apiUrl,
  createApiClient,
  isProblem,
  toApiError,
  unwrap,
  type FetchResult,
  type Problem,
} from "./client";
export { describeError } from "./errors";
