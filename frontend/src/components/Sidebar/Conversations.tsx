import {
  Link as RouterLink,
  useNavigate,
  useSearch,
} from "@tanstack/react-router"
import { MoreHorizontal, Pencil, Plus, Trash2 } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import {
  useConversationList,
  useConversationStore,
} from "@/hooks/useConversations"
import type { Conversation } from "@/lib/conversationStore"

const titleOf = (conversation: Conversation) =>
  conversation.title || "New Conversation"

/** Starts a new Conversation, and lists, renames and deletes the others. */
export function Conversations() {
  const conversations = useConversationList()
  const { conversation: activeId } = useSearch({ strict: false })
  const { isMobile, setOpenMobile } = useSidebar()
  const [renaming, setRenaming] = useState<Conversation | null>(null)
  const [deleting, setDeleting] = useState<Conversation | null>(null)

  // On a phone the list is a drawer: close it once the owner has chosen.
  const closeDrawer = () => {
    if (isMobile) setOpenMobile(false)
  }

  return (
    <>
      <SidebarGroup>
        <SidebarGroupContent>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton tooltip="New Conversation" asChild>
                <RouterLink to="/" search={{}} onClick={closeDrawer}>
                  <Plus />
                  <span>New Conversation</span>
                </RouterLink>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarGroupContent>
      </SidebarGroup>
      <SidebarGroup className="group-data-[collapsible=icon]:hidden">
        <SidebarGroupLabel>Conversations</SidebarGroupLabel>
        <SidebarGroupContent>
          <SidebarMenu data-testid="conversation-list">
            {conversations.map((conversation) => (
              <SidebarMenuItem key={conversation.id}>
                <SidebarMenuButton
                  asChild
                  isActive={conversation.id === activeId}
                >
                  <RouterLink
                    to="/"
                    search={{ conversation: conversation.id }}
                    onClick={closeDrawer}
                  >
                    <span>{titleOf(conversation)}</span>
                  </RouterLink>
                </SidebarMenuButton>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <SidebarMenuAction
                      showOnHover
                      aria-label={`Actions for ${titleOf(conversation)}`}
                    >
                      <MoreHorizontal />
                    </SidebarMenuAction>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent side="right" align="start">
                    <DropdownMenuItem
                      onSelect={() => setRenaming(conversation)}
                    >
                      <Pencil />
                      Rename
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      variant="destructive"
                      onSelect={() => setDeleting(conversation)}
                    >
                      <Trash2 />
                      Delete
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </SidebarMenuItem>
            ))}
          </SidebarMenu>
        </SidebarGroupContent>
      </SidebarGroup>
      {renaming && (
        <RenameDialog
          conversation={renaming}
          onClose={() => setRenaming(null)}
        />
      )}
      {deleting && (
        <DeleteDialog
          conversation={deleting}
          isActive={deleting.id === activeId}
          onClose={() => setDeleting(null)}
        />
      )}
    </>
  )
}

function RenameDialog({
  conversation,
  onClose,
}: {
  conversation: Conversation
  onClose: () => void
}) {
  const store = useConversationStore()
  const [title, setTitle] = useState(titleOf(conversation))

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            store.rename(conversation.id, title)
            onClose()
          }}
        >
          <DialogHeader>
            <DialogTitle>Rename Conversation</DialogTitle>
          </DialogHeader>
          <Input
            aria-label="Title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            autoFocus
          />
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!title.trim()}>
              Rename
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function DeleteDialog({
  conversation,
  isActive,
  onClose,
}: {
  conversation: Conversation
  isActive: boolean
  onClose: () => void
}) {
  const store = useConversationStore()
  const navigate = useNavigate()

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete Conversation?</DialogTitle>
          <DialogDescription>
            “{titleOf(conversation)}” and all its Messages will be deleted from
            this browser. This can't be undone.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            onClick={() => {
              store.delete(conversation.id)
              if (isActive) void navigate({ to: "/", search: {} })
              onClose()
            }}
          >
            Delete
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
