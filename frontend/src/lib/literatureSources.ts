export type LiteratureLimitation =
  | "abstract_link_only"
  | "full_text_not_available"
  | "full_text_not_read"
  | "full_text_unavailable"
  | "full_text_malformed"
  | "full_text_rights_unverified"
  | "full_text_no_passage"

export type LiteratureSource = {
  id: string
  source: string
  external_id: string
  title: string
  url: string
  pmid: string | null
  pmcid: string | null
  doi: string | null
  authors: string | null
  journal: string | null
  published: string | null
  version: string | null
  is_preprint: boolean
  access_level: "metadata" | "abstract" | "full_text"
  limitations: LiteratureLimitation[]
  license: string | null
  reuse_allowed: boolean
  excerpt: string | null
  excerpt_locator: string | null
  section_title: string | null
}

export type LiteratureSearch = {
  id: string
  message_id: number
  query: string
  service: "Europe PMC"
  parameters: Record<string, string>
  searched_at: string
  status:
    | "completed"
    | "partial"
    | "empty"
    | "unavailable"
    | "rate_limited"
    | "malformed"
  total_hits: number | null
  omitted_records: number
  sources: LiteratureSource[]
}

export function literatureQueryKey(researcher: string, projectId: string) {
  return ["research", researcher, "literature", projectId]
}
