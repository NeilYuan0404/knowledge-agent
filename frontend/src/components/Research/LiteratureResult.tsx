import type {
  LiteratureLimitation,
  LiteratureSearch,
  LiteratureSource,
} from "@/lib/literatureSources"

const accessText: Record<LiteratureSource["access_level"], string> = {
  metadata: "书目信息",
  abstract: "摘要可查",
  full_text: "已查阅全文片段",
}

const limitationText: Record<LiteratureLimitation, string> = {
  abstract_link_only: "摘要可在原始来源查看，工作区仅保留链接。",
  full_text_not_available: "未获取开放全文。",
  full_text_not_read: "本次检索未读取此全文。",
  full_text_unavailable: "暂时无法获取全文。",
  full_text_malformed: "无法验证返回的全文与此记录匹配。",
  full_text_rights_unverified: "当前许可未明确允许保留全文片段。",
  full_text_no_passage: "未找到可引用的正文片段。",
}

function SourceCitation({ source }: { source: LiteratureSource }) {
  const bibliography = [
    source.authors,
    source.journal,
    source.published,
  ].filter(Boolean)
  const identifiers = [
    `${source.source}:${source.external_id}`,
    source.pmid && source.source !== "MED" && `PMID ${source.pmid}`,
    source.pmcid && source.source !== "PMC" && source.pmcid,
    source.doi && `DOI ${source.doi}`,
    source.version && `版本 ${source.version}`,
  ].filter(Boolean)
  return (
    <li className="grid gap-1 rounded-md border p-3">
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
        <span>{accessText[source.access_level]}</span>
        {source.is_preprint && <span>预印本</span>}
      </div>
      <a
        href={source.url}
        className="wrap-anywhere font-medium underline underline-offset-2"
        target="_blank"
        rel="noreferrer"
      >
        {source.title}
      </a>
      {bibliography.length > 0 && <p>{bibliography.join(" · ")}</p>}
      <p className="wrap-anywhere text-xs text-muted-foreground">
        {identifiers.join(" · ")}
      </p>
      {source.reuse_allowed && source.excerpt && (
        <blockquote className="mt-2 border-l-2 pl-3">
          <p className="text-xs font-medium">
            来源原文 · {source.section_title}
          </p>
          <p>{source.excerpt}</p>
        </blockquote>
      )}
      {source.license && (
        <a
          href={source.license}
          className="text-xs underline underline-offset-2"
          target="_blank"
          rel="noreferrer"
        >
          查看来源许可
        </a>
      )}
      {source.limitations.map((limitation) => (
        <p key={limitation} className="text-xs text-muted-foreground">
          {limitationText[limitation]}
        </p>
      ))}
    </li>
  )
}

export function LiteratureResult({ search }: { search: LiteratureSearch }) {
  return (
    <section className="mt-3 grid gap-3 text-sm" aria-label="文献检索结果">
      <div className="grid gap-1 text-xs text-muted-foreground">
        <p>
          {search.service} ·{" "}
          <time dateTime={search.searched_at}>
            {new Date(search.searched_at).toLocaleString()}
          </time>
        </p>
        <p className="wrap-anywhere">公开检索式 · {search.query}</p>
        {search.total_hits !== null && (
          <p>
            {search.total_hits} 条匹配记录，已保留 {search.sources.length} 条。
            {search.omitted_records > 0 &&
              ` 已略过 ${search.omitted_records} 条无效或重复记录。`}
          </p>
        )}
      </div>
      {search.sources.length > 0 && (
        <>
          <ul aria-label="可追溯来源" className="grid gap-2">
            {search.sources.map((source) => (
              <SourceCitation key={source.id} source={source} />
            ))}
          </ul>
          <p className="text-xs text-muted-foreground">
            检索限于返回的首批记录。研究结论仍待结合原文和其他证据核实。
          </p>
        </>
      )}
    </section>
  )
}
