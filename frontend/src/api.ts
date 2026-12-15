/** Requests to the app's own API. The session travels in a cookie the page cannot read. */

let onSignedOut = () => {};

export function whenSignedOut(handler: () => void) {
  onSignedOut = handler;
}

const listeners = new Set<() => void>();

/** Calls back after every saved change, for figures that any change can alter. */
export function whenChanged(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

/** For a change that was made elsewhere, such as by a sync, but is known here. */
export function announceChange() {
  listeners.forEach((listener) => listener());
}

export async function api(path: string, method = 'GET', body?: unknown) {
  // a file is sent as it is, everything else as JSON
  const file = body instanceof Blob;
  const response = await fetch(path, {
    method,
    headers: body
      ? { 'Content-Type': file ? body.type || 'application/octet-stream' : 'application/json' }
      : undefined,
    body: file ? body : body ? JSON.stringify(body) : undefined,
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
    /** the server's structured refusal, when it sends one */
    readonly detail?: unknown,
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
  let message = 'Something went wrong on the server. Try again.';
  if ([409, 413, 415, 422].includes(response.status) && typeof said === 'string') message = said;
  else if (response.status === 422) message = 'Check the values.';
  else if (response.status === 404) message = 'Not found.';
  return new ApiError(message, response.status, detail);
}

/** The answer as data; anything else is thrown with a message fit to show. */
export async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await api(path, method, body);
  } catch {
    throw new ApiError('The server cannot be reached.', 0);
  }
  if (!response.ok) throw await problem(response);
  const answer = (response.status === 204 ? undefined : await response.json()) as T;
  if (method !== 'GET') announceChange();
  return answer;
}

export const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : 'Something went wrong. Try again.';
