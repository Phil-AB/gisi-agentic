"use client"

import Link from "next/link"
import Image from "next/image"
import { usePathname } from "next/navigation"
import { BarChart3, FolderOpen, Plus, Settings, LogOut } from "lucide-react"

export default function Sidebar() {
  const pathname = usePathname()

  const navItems = [
    { href: "/", icon: BarChart3, label: "Dashboard" },
    { href: "/applications", icon: FolderOpen, label: "Applications" },
    { href: "/applications/new", icon: Plus, label: "New Application" },
  ]

  const isActive = (href: string) => {
    if (pathname === href) return true
    if (href === "/") return false
    if (!pathname.startsWith(href + "/")) return false
    // Don't highlight parent if a more specific nav item matches
    return !navItems.some((item) => item.href !== href && item.href.startsWith(href) && (pathname === item.href || pathname.startsWith(item.href + "/")))
  }

  return (
    <aside className="w-64 bg-card border-r border-border flex flex-col">
      {/* Header */}
      <div className="p-6 border-b border-border">
        <div className="flex items-center gap-3">
          <Image src="/gisi-logo.png" alt="GISI Logo" width={40} height={40} className="rounded" />
          <h1 className="text-xl font-bold">GISI</h1>
        </div>
        <p className="text-xs text-muted-foreground mt-1">CV Screening & Applications</p>
      </div>

      {/* Main Navigation */}
      <nav className="flex-1 p-4 space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon
          const active = isActive(item.href)
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 px-4 py-3 rounded-lg transition-colors text-sm font-medium ${
                active ? "bg-primary text-primary-foreground" : "text-foreground hover:bg-muted"
              }`}
            >
              <Icon className="w-5 h-5" />
              <span>{item.label}</span>
            </Link>
          )
        })}

      </nav>

      {/* Footer */}
      <div className="p-4 border-t border-border space-y-1">
        <button className="w-full flex items-center gap-3 px-4 py-2 rounded-lg text-foreground hover:bg-muted transition-colors text-sm">
          <Settings className="w-5 h-5" />
          <span className="font-medium">Settings</span>
        </button>
        <button className="w-full flex items-center gap-3 px-4 py-2 rounded-lg text-foreground hover:bg-muted transition-colors text-sm">
          <LogOut className="w-5 h-5" />
          <span className="font-medium">Logout</span>
        </button>
      </div>
    </aside>
  )
}
