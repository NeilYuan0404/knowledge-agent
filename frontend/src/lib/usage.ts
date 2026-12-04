import { useQuery } from "@tanstack/react-query"

import { type UsagePublic, UsageService } from "@/client"
import { queryClient } from "./queryClient"

/**
 * Token usage this calendar month (UTC): fetched from the server, then kept
 * current by the usage each reply's final event carries.
 */

const usageKey = ["usage"]

export function useUsage() {
  return useQuery<UsagePublic>({
    queryKey: usageKey,
    queryFn: async () => (await UsageService.readUsage()).data,
  })
}

/** Shows the usage a reply's final event reported. */
export function showUsage(usage: UsagePublic) {
  queryClient.setQueryData(usageKey, usage)
}

/** Fetches usage again, after a reply that ended without reporting it. */
export function refreshUsage() {
  void queryClient.invalidateQueries({ queryKey: usageKey })
}
