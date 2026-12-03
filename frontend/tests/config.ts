import path from "node:path"
import { fileURLToPath } from "node:url"
import dotenv from "dotenv"

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

dotenv.config({ path: path.join(__dirname, "../../.env") })

function getEnvVar(name: string): string {
  const value = process.env[name]
  if (!value) {
    throw new Error(`Environment variable ${name} is undefined`)
  }
  return value
}

/**
 * The backend under test, for requests sent from Node (the `request`
 * fixture) rather than the browser: Node can't resolve the browser's
 * app.test (see playwright.config.ts).
 */
export const apiUrl = process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:8001"

export const firstSuperuser = getEnvVar("FIRST_SUPERUSER")
export const firstSuperuserPassword = getEnvVar("FIRST_SUPERUSER_PASSWORD")
