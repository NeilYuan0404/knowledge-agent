import { Link } from "@tanstack/react-router"
import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}
export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  const content = (
    <span className={cn("font-semibold", className)}>
      {variant === "icon" ? "KA" : "Knowledge Agent"}
    </span>
  )
  return asLink ? <Link to="/">{content}</Link> : content
}
