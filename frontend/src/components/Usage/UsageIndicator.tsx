import { useUsage } from "@/lib/usage"

/** Tokens used this month, marked approximate when some are estimates. */
export function UsageIndicator() {
  const { data: usage } = useUsage()
  if (!usage) return null
  const tokens = usage.tokens_used.toLocaleString("en-US")
  return (
    <p
      data-testid="usage-indicator"
      data-tokens={usage.tokens_used}
      className="text-muted-foreground text-xs"
      title={
        usage.approximate
          ? "Some figures are estimates: the model provider did not report usage for every request."
          : undefined
      }
    >
      {usage.approximate ? `≈${tokens}` : tokens} tokens this month
      {usage.approximate && " (approximate)"}
    </p>
  )
}
