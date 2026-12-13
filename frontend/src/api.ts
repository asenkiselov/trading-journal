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
