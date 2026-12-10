// The ways a call can fail, shared by the API client and static mode
// (api/errors.ts maps them to what a page shows).

/** The API answered with an error status; `body` is its parsed JSON, or null. */
export class ApiError extends Error {
  readonly status: number;
  readonly body: unknown;
  constructor(status: number, body: unknown, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

/** The request never got an answer (offline, server down, DNS). */
export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NetworkError";
  }
}

/** Static mode was asked for a keyword or regex search, which it cannot do (DESIGN 11.2). */
export class SearchUnavailable extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SearchUnavailable";
  }
}
