import { createFileRoute } from "@tanstack/react-router"

import { Chat } from "@/components/Chat/Chat"

export const Route = createFileRoute("/_layout/")({
  component: Chat,
  head: () => ({
    meta: [
      {
        title: "Chat - Knowledge Agent",
      },
    ],
  }),
})
