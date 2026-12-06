import { isAxiosError } from "axios"

import { ResearchAuthService, ResearchProjectsService } from "@/client"
import { createClient } from "@/client/client"

const client = createClient({ baseURL: "", throwOnError: true })

export function researchStatus(error: unknown) {
  return isAxiosError(error) ? error.response?.status : undefined
}

function researcherOptions(researcher: string) {
  return { client, headers: { "x-researcher-id": researcher } }
}

export const researchApi = {
  session: async (signal: AbortSignal) =>
    (await ResearchAuthService.authCheckSession({ client, signal })).data,
  enroll: (token: string, password: string) =>
    ResearchAuthService.authEnroll({ client, body: { token, password } }),
  login: (email: string, password: string) =>
    ResearchAuthService.authLogin({ client, body: { email, password } }),
  logout: (researcher: string) =>
    ResearchAuthService.authLogout(researcherOptions(researcher)),
  listProjects: async (researcher: string, signal: AbortSignal) =>
    (
      await ResearchProjectsService.projectsListProjects({
        ...researcherOptions(researcher),
        signal,
      })
    ).data,
  createProject: async (
    researcher: string,
    title: string,
    question: string,
    request_id: string,
  ) =>
    (
      await ResearchProjectsService.projectsCreateProject({
        ...researcherOptions(researcher),
        body: { title, question, request_id },
      })
    ).data,
  conversation: async (
    researcher: string,
    project_id: string,
    conversation_id: string,
    signal: AbortSignal,
  ) =>
    (
      await ResearchProjectsService.projectsReadConversation({
        ...researcherOptions(researcher),
        path: { project_id, conversation_id },
        signal,
      })
    ).data,
  appendMessage: (
    researcher: string,
    project_id: string,
    conversation_id: string,
    content: string,
    request_id: string,
  ) =>
    ResearchProjectsService.projectsAppendMessage({
      ...researcherOptions(researcher),
      path: { project_id, conversation_id },
      body: { content, request_id },
    }),
}
