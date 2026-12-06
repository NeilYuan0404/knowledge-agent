import { isAxiosError } from "axios"

import {
  type Body_research_materials_upload_material,
  type ConfirmationInput,
  type EditInput,
  type GrantInput,
  type ObjectiveInput,
  type OutputInput,
  type ProposalInput,
  type RepeatObjectiveInput,
  ResearchAuthService,
  ResearchLiteratureService,
  ResearchMaterialsService,
  ResearchMemoryService,
  ResearchObjectivesService,
  ResearchOutputsService,
  ResearchProjectsService,
  type ResumeObjectiveInput,
  type ReviewInput,
  type UseRevisionInput,
} from "@/client"
import { createClient } from "@/client/client"

const client = createClient({ baseURL: "", throwOnError: true })

export function researchStatus(error: unknown) {
  return isAxiosError(error) ? error.response?.status : undefined
}

function researcherOptions(researcher: string) {
  return { client, headers: { "x-researcher-id": researcher } }
}

export function objectiveQueryKey(
  researcher: string,
  projectId: string,
  conversationId: string,
) {
  return ["research", researcher, "objective", projectId, conversationId]
}

type ConversationPath = { project_id: string; conversation_id: string }
type ObjectivePath = ConversationPath & { objective_id: string }
type OutputPath = { project_id: string; output_id: string }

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
  literatureSearches: async (
    researcher: string,
    project_id: string,
    signal: AbortSignal,
  ) =>
    (
      await ResearchLiteratureService.literatureListLiteratureSearches({
        ...researcherOptions(researcher),
        path: { project_id },
        signal,
      })
    ).data,
  materials: async (
    researcher: string,
    project_id: string,
    signal: AbortSignal,
  ) =>
    (
      await ResearchMaterialsService.materialsListMaterials({
        ...researcherOptions(researcher),
        path: { project_id },
        signal,
      })
    ).data,
  uploadMaterial: (
    researcher: string,
    project_id: string,
    body: Body_research_materials_upload_material,
  ) =>
    ResearchMaterialsService.materialsUploadMaterial({
      ...researcherOptions(researcher),
      path: { project_id },
      body,
    }),
  materialGrants: async (
    researcher: string,
    project_id: string,
    signal: AbortSignal,
  ) =>
    (
      await ResearchMaterialsService.materialsListMaterialGrants({
        ...researcherOptions(researcher),
        path: { project_id },
        signal,
      })
    ).data,
  grantMaterial: (researcher: string, project_id: string, body: GrantInput) =>
    ResearchMaterialsService.materialsGrantMaterial({
      ...researcherOptions(researcher),
      path: { project_id },
      body,
    }),
  revokeMaterialGrant: (
    researcher: string,
    project_id: string,
    grant_id: string,
  ) =>
    ResearchMaterialsService.materialsRevokeMaterialGrant({
      ...researcherOptions(researcher),
      path: { project_id, grant_id },
    }),
  materialContext: async (
    researcher: string,
    project_id: string,
    signal: AbortSignal,
  ) =>
    (
      await ResearchMaterialsService.materialsListMaterialContext({
        ...researcherOptions(researcher),
        path: { project_id },
        signal,
      })
    ).data,
  projectMemory: async (
    researcher: string,
    project_id: string,
    signal: AbortSignal,
  ) =>
    (
      await ResearchMemoryService.memoryReadProjectMemory({
        ...researcherOptions(researcher),
        path: { project_id },
        signal,
      })
    ).data,
  recordProposal: (
    researcher: string,
    project_id: string,
    body: ProposalInput,
  ) =>
    ResearchMemoryService.memoryRecordProposal({
      ...researcherOptions(researcher),
      path: { project_id },
      body,
    }),
  confirmProposals: (
    researcher: string,
    project_id: string,
    body: ConfirmationInput,
  ) =>
    ResearchMemoryService.memoryConfirmProposals({
      ...researcherOptions(researcher),
      path: { project_id },
      body,
    }),
  outputs: async (
    researcher: string,
    project_id: string,
    signal: AbortSignal,
  ) =>
    (
      await ResearchOutputsService.outputsListOutputs({
        ...researcherOptions(researcher),
        path: { project_id },
        signal,
      })
    ).data,
  output: async (researcher: string, path: OutputPath, signal: AbortSignal) =>
    (
      await ResearchOutputsService.outputsReadOutput({
        ...researcherOptions(researcher),
        path,
        signal,
      })
    ).data,
  createOutput: async (
    researcher: string,
    project_id: string,
    body: OutputInput,
  ) =>
    (
      await ResearchOutputsService.outputsStartOutput({
        ...researcherOptions(researcher),
        path: { project_id },
        body,
      })
    ).data,
  saveOutputEdit: async (
    researcher: string,
    path: OutputPath,
    body: EditInput,
  ) =>
    (
      await ResearchOutputsService.outputsSaveEdit({
        ...researcherOptions(researcher),
        path,
        body,
      })
    ).data,
  applyOutputProposal: async (
    researcher: string,
    path: OutputPath,
    body: UseRevisionInput,
  ) =>
    (
      await ResearchOutputsService.outputsApplyProposal({
        ...researcherOptions(researcher),
        path,
        body,
      })
    ).data,
  restoreOutputRevision: async (
    researcher: string,
    path: OutputPath,
    body: UseRevisionInput,
  ) =>
    (
      await ResearchOutputsService.outputsRestoreRevision({
        ...researcherOptions(researcher),
        path,
        body,
      })
    ).data,
  reviewOutput: async (
    researcher: string,
    path: OutputPath,
    body: ReviewInput,
  ) =>
    (
      await ResearchOutputsService.outputsReviewRevision({
        ...researcherOptions(researcher),
        path,
        body,
      })
    ).data,
  objectiveWorkspace: async (
    researcher: string,
    path: ConversationPath,
    signal: AbortSignal,
  ) =>
    (
      await ResearchObjectivesService.objectivesReadObjectiveWorkspace({
        ...researcherOptions(researcher),
        path,
        signal,
      })
    ).data,
  startObjective: async (
    researcher: string,
    path: ConversationPath,
    body: ObjectiveInput,
  ) =>
    (
      await ResearchObjectivesService.objectivesStartObjective({
        ...researcherOptions(researcher),
        path,
        body,
      })
    ).data,
  stopObjective: async (researcher: string, path: ObjectivePath) =>
    (
      await ResearchObjectivesService.objectivesStopObjective({
        ...researcherOptions(researcher),
        path,
      })
    ).data,
  retryObjective: async (
    researcher: string,
    path: ObjectivePath,
    body: RepeatObjectiveInput,
  ) =>
    (
      await ResearchObjectivesService.objectivesRetryObjective({
        ...researcherOptions(researcher),
        path,
        body,
      })
    ).data,
  resumeObjective: async (
    researcher: string,
    path: ObjectivePath,
    body: ResumeObjectiveInput,
  ) =>
    (
      await ResearchObjectivesService.objectivesResumeObjective({
        ...researcherOptions(researcher),
        path,
        body,
      })
    ).data,
}
