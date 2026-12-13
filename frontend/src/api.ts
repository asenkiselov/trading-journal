/** Requests to the app's own API. The session travels in a cookie the page cannot read. */

let onSignedOut = () => {};

export function whenSignedOut(handler: () => void) {
  onSignedOut = handler;
}

export async function api(path: string, method = 'GET', body?: unknown) {
  const response = await fetch(path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  // a refused sign-in is also 401, but the form handles that itself
  const signingIn = method === 'POST' && path === '/api/sessions';
  if (response.status === 401 && !signingIn) onSignedOut();
  return response;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function problem(response: Response) {
  const detail = await response
    .json()
    .then((body) => body?.detail)
    .catch(() => undefined);
  // the server's own sentences are shown; lists of field errors are not
  const said = typeof detail === 'string' ? detail : detail?.message;
  if ((response.status === 409 || response.status === 422) && typeof said === 'string') return said;
  if (response.status === 422) return 'Check the values.';
  if (response.status === 404) return 'Not found.';
  return 'Something went wrong on the server. Try again.';
}

/** The answer as data; anything else is thrown with a message fit to show. */
export async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await api(path, method, body);
  } catch {
    throw new ApiError('The server cannot be reached.', 0);
  }
  if (!response.ok) throw new ApiError(await problem(response), response.status);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : 'Something went wrong. Try again.';
