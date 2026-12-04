import { expect, test as setup } from "@playwright/test"
import { apiUrl, firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { receivedRequests } from "./fakeProvider.ts"

/**
 * Refuse to run if the backend under test is not using the fake model
 * provider (for example, `docker compose run playwright` with a real
 * LLM_BASE_URL in .env), so no test calls a real, paid API.
 */
setup("backend uses the fake model provider", async ({ request }) => {
  const login = await request.post(`${apiUrl}/api/v1/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const { access_token } = await login.json()
  const probe = `fake-provider-probe-${Date.now()}`

  await request.post(`${apiUrl}/api/v1/chat/`, {
    headers: { Authorization: `Bearer ${access_token}` },
    data: { messages: [{ author: "owner", content: probe }] },
  })

  expect(
    await receivedRequests(request, probe),
    "The backend is not pointed at the fake model provider. Set " +
      "LLM_BASE_URL to the fake (see playwright.config.ts) before running.",
  ).toHaveLength(1)
})
