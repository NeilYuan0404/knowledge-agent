import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query"
import { AxiosError } from "axios"

import { isSessionExpired, signInAgain } from "./session"

const handleApiError = (error: Error) => {
  if (error instanceof AxiosError && isSessionExpired(error.response?.status)) {
    signInAgain()
  }
}

/** The app's one query client, also for code outside React components. */
export const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: handleApiError,
  }),
  mutationCache: new MutationCache({
    onError: handleApiError,
  }),
})
