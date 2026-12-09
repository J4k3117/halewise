// SPDX-License-Identifier: AGPL-3.0-only

import createClient, { type Client, type ClientOptions } from "openapi-fetch";

import type { components } from "./gen/core";

/** RFC 9457 problem details as returned by the backend (`application/problem+json`). */
export type Problem = components["schemas"]["Problem"];

/**
 * Header that marks requests as coming from the Halewise UI. Mutating endpoints require it
 * (or a JSON body) as CSRF protection.
 */
export const HALEWISE_HEADER = { "X-Halewise": "1" } as const;

/** Error thrown for non-2xx responses; carries the problem details if the server sent them. */
export class ApiError extends Error {
  /** HTTP status code. */
  readonly status: number;
  /** Parsed problem details, if the body was `application/problem+json`. */
  readonly problem: Problem | null;

  /**
   * @param status - HTTP status code.
   * @param problem - Parsed problem details or `null`.
   * @param fallbackMessage - Message used when the problem has no `detail`/`title`.
   */
  constructor(status: number, problem: Problem | null, fallbackMessage: string) {
    super(problem?.detail ?? problem?.title ?? fallbackMessage);
    this.name = "ApiError";
    this.status = status;
    this.problem = problem;
  }
}

/**
 * Checks whether a value looks like RFC 9457 problem details.
 *
 * @param value - Parsed JSON body.
 * @returns `true` for objects with a numeric `status` and a string `title`.
 */
export function isProblem(value: unknown): value is Problem {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as { status?: unknown }).status === "number" &&
    typeof (value as { title?: unknown }).title === "string"
  );
}

/**
 * Converts a failed response into an {@link ApiError} (reads the body once).
 *
 * @param response - A response with a non-2xx status.
 * @returns The error to throw.
 */
export async function toApiError(response: Response): Promise<ApiError> {
  let problem: Problem | null = null;
  try {
    const body: unknown = await response.json();
    problem = isProblem(body) ? body : null;
  } catch {
    // Not JSON: keep the generic message.
  }
  return new ApiError(response.status, problem, `HTTP ${String(response.status)} ${response.statusText}`.trim());
}

/**
 * Resolves an API path against the current origin (the backend serves the UI and the API).
 *
 * @param path - Absolute path such as `/api/system/health`.
 * @returns An absolute URL string.
 */
export function apiUrl(path: string): string {
  return new URL(path, window.location.origin).toString();
}

/**
 * Creates a typed API client for one backend module.
 *
 * @typeParam Paths - The `paths` interface generated into `src/lib/api/gen/<module>.ts`.
 * @param options - Extra openapi-fetch options.
 * @returns An openapi-fetch client that sends `X-Halewise: 1` with every request.
 * @example
 * ```ts
 * import type { paths } from "../../lib/api/gen/srs";
 * const srs = createApiClient<paths>();
 * const counts = unwrap(await srs.GET("/api/srs/counts"));
 * ```
 */
export function createApiClient<Paths extends object>(options: ClientOptions = {}): Client<Paths> {
  return createClient<Paths>({
    baseUrl: window.location.origin,
    headers: HALEWISE_HEADER,
    // Late binding: tests and mocks may replace `fetch` after this client was created.
    fetch: (request) => globalThis.fetch(request),
    ...options,
  });
}

/** Result shape of an openapi-fetch call. */
export interface FetchResult<T> {
  readonly data?: T;
  readonly error?: unknown;
  readonly response: Response;
}

/**
 * Returns the data of a successful openapi-fetch call or throws an {@link ApiError}.
 *
 * @param result - Result of `client.GET/POST/...`.
 * @returns The response data.
 * @throws ApiError for non-2xx responses.
 */
export function unwrap<T>(result: FetchResult<T>): T {
  const { response } = result;
  if (!response.ok) {
    const problem = isProblem(result.error) ? result.error : null;
    throw new ApiError(response.status, problem, `HTTP ${String(response.status)}`);
  }
  return result.data as T;
}
