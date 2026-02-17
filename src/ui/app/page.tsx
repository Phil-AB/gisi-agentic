"use client"

import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { FileText, CheckCircle, AlertCircle, TrendingUp, Users, Clock, ArrowRight, Plus } from "lucide-react"
import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import { formatDistanceToNow } from "date-fns"

// Status badge component
function StatusBadge({ status }: { status: string }) {
  const config: Record<string, { color: string; icon: typeof CheckCircle; label: string }> = {
    new: { color: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400", icon: FileText, label: "New" },
    screened: { color: "bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400", icon: Clock, label: "Screened" },
    pending_review: { color: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400", icon: AlertCircle, label: "Review Needed" },
    approved: { color: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400", icon: CheckCircle, label: "Approved" },
    paid: { color: "bg-cyan-100 text-cyan-700 dark:bg-cyan-900/30 dark:text-cyan-400", icon: TrendingUp, label: "Paid" },
  }

  const { color, icon: Icon, label } = config[status] || config.new

  return (
    <span className={`inline-flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium ${color}`}>
      <Icon className="w-3 h-3" />
      {label}
    </span>
  )
}

export default function Dashboard() {
  // Fetch application statistics
  const {
    data: statsData,
    isLoading: statsLoading,
    error: statsError,
  } = useQuery({
    queryKey: ["application-stats"],
    queryFn: () => apiClient.getApplicationStats(),
    refetchInterval: 30000,
    staleTime: 10000,
  })

  // Fetch recent activity
  const {
    data: recentActivity,
    isLoading: activityLoading,
  } = useQuery({
    queryKey: ["recent-activity"],
    queryFn: () => apiClient.getRecentActivity(),
    refetchInterval: 15000,
    staleTime: 5000,
  })

  const stats = [
    {
      label: "New Applications",
      value: statsData?.new_applications ?? "—",
      change: statsData ? "Awaiting screening" : "Loading...",
      icon: FileText,
      color: "bg-blue-100 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400",
      href: "/applications?status=new",
    },
    {
      label: "Pending Review",
      value: statsData?.pending_review ?? "—",
      change: statsData ? "Awaiting admin decision" : "Loading...",
      icon: AlertCircle,
      color: "bg-purple-100 text-purple-600 dark:bg-purple-900/30 dark:text-purple-400",
      href: "/applications?status=pending_review",
    },
    {
      label: "Approved Today",
      value: statsData?.approved_today ?? "—",
      change: statsData ? "Payment links sent" : "Loading...",
      icon: CheckCircle,
      color: "bg-green-100 text-green-600 dark:bg-green-900/30 dark:text-green-400",
      href: "/applications?status=approved",
    },
    {
      label: "Total Candidates",
      value: statsData?.total_candidates ?? "—",
      change: statsData ? "All time applications" : "Loading...",
      icon: Users,
      color: "bg-amber-100 text-amber-600 dark:bg-amber-900/30 dark:text-amber-400",
      href: "/applications",
    },
  ]

  const recentActivities = recentActivity ?? []

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground mb-2">Dashboard</h1>
          <p className="text-muted-foreground">
            {statsError
              ? "Error loading dashboard data. Please try again later."
              : "Welcome back! Here's what's happening with applications today."}
          </p>
        </div>
        <Link href="/applications/new">
          <Button className="bg-primary hover:bg-primary/90">
            <Plus className="w-4 h-4 mr-2" />
            New Application
          </Button>
        </Link>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        {stats.map((stat) => {
          const Icon = stat.icon
          return (
            <Link key={stat.label} href={stat.href}>
              <Card className="p-6 hover:shadow-lg transition-shadow cursor-pointer h-full">
                <div className="flex items-start justify-between mb-4">
                  <div className="flex-1">
                    <p className="text-sm text-muted-foreground mb-1">{stat.label}</p>
                    <p className="text-3xl font-bold text-foreground">
                      {statsLoading ? "..." : stat.value}
                    </p>
                  </div>
                  <div className={`p-2 rounded-lg ${stat.color}`}>
                    <Icon className="w-5 h-5" />
                  </div>
                </div>
                <p className="text-sm text-muted-foreground">{stat.change}</p>
              </Card>
            </Link>
          )
        })}
      </div>

      {/* Quick Actions & Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Quick Actions */}
        <Card className="p-6">
          <h2 className="text-lg font-bold text-foreground mb-4">Quick Actions</h2>
          <div className="space-y-2">
            <Link href="/applications/new" className="block">
              <Button variant="outline" className="w-full justify-between bg-transparent">
                Add New Application
                <ArrowRight className="w-4 h-4" />
              </Button>
            </Link>
            <Link href="/applications?status=pending_review" className="block">
              <Button variant="outline" className="w-full justify-between bg-transparent">
                Review Pending ({statsData?.pending_review ?? 0})
                <ArrowRight className="w-4 h-4" />
              </Button>
            </Link>
            <Link href="/applications" className="block">
              <Button variant="outline" className="w-full justify-between bg-transparent">
                View All Applications
                <ArrowRight className="w-4 h-4" />
              </Button>
            </Link>
          </div>

          {/* Status Legend */}
          <div className="mt-6 pt-6 border-t border-border">
            <h3 className="text-sm font-semibold text-foreground mb-3">Application Status</h3>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 rounded-full bg-blue-500" />
                <span className="text-muted-foreground">New</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 rounded-full bg-amber-500" />
                <span className="text-muted-foreground">Screened</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 rounded-full bg-purple-500" />
                <span className="text-muted-foreground">Review Needed</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 rounded-full bg-green-500" />
                <span className="text-muted-foreground">Approved</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 rounded-full bg-cyan-500" />
                <span className="text-muted-foreground">Paid</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 rounded-full bg-red-500" />
                <span className="text-muted-foreground">Rejected</span>
              </div>
            </div>
          </div>
        </Card>

        {/* Recent Activity */}
        <Card className="p-6 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-bold text-foreground">Recent Activity</h2>
            <Link href="/applications" className="text-sm text-primary hover:underline">
              View All
            </Link>
          </div>
          <div className="space-y-3">
            {activityLoading ? (
              <div className="flex items-center justify-center py-8">
                <div className="text-muted-foreground text-sm">Loading activity...</div>
              </div>
            ) : recentActivities.length === 0 ? (
              <div className="flex items-center justify-center py-8">
                <div className="text-muted-foreground text-sm">No recent activity</div>
              </div>
            ) : (
              recentActivities.map((activity: any) => (
                <Link
                  key={activity.id}
                  href={`/applications/${activity.id}`}
                  className="block"
                >
                  <div className="flex items-center gap-3 p-3 rounded-lg hover:bg-muted transition-colors">
                    <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center">
                      {activity.candidate_name?.charAt(0) || "?"}
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-foreground truncate">
                        {activity.candidate_name || "Unknown Candidate"}
                      </p>
                      <p className="text-xs text-muted-foreground truncate">
                        {activity.course_name || "Unknown Course"}
                      </p>
                    </div>
                    <StatusBadge status={activity.status} />
                    <span className="text-xs text-muted-foreground whitespace-nowrap">
                      {activity.created_at && formatDistanceToNow(new Date(activity.created_at), { addSuffix: true })}
                    </span>
                  </div>
                </Link>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  )
}
