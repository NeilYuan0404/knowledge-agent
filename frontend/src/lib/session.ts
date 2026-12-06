/** The login session, as far as pages outside the login form need it. */

/**
 * Whether an HTTP status means the session has ended: 401, for a missing,
 * expired or invalid token. A 403, should the server send one, refuses a
 * signed-in owner rather than ending the session.
 */
export function isSessionExpired(status: number | undefined): boolean {
  return status === 401
}

/**
 * Sends the owner to sign in because their session expired, then back to
 * `returnTo` (by default, the page they are on).
 */
export function signInAgain(
  returnTo = window.location.pathname + window.location.search,
) {
  localStorage.removeItem("access_token")
  const search = new URLSearchParams({ redirect: returnTo })
  window.location.href = `/login?${search}`
}

/** Where to go after signing in: `target` if it is a page of this app. */
export function safeRedirect(target: string | null | undefined): string {
  // Not "//host" or "/\host": browsers read those as another site.
  return target?.startsWith("/") && !/^\/[/\\]/.test(target) ? target : "/"
}
