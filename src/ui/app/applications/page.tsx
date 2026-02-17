"use client"

import { useState, useEffect, Suspense } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  FileText,
  Clock,
  CheckCircle,
  Search,
  Filter,
  Loader2,
  X,
  Trash2,
} from "lucide-react"
import Link from "next/link"
import { formatDistanceToNow } from "date-fns"
import { useSearchParams } from "next/navigation"
import { toast } from "sonner"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"

// Status configuration
const STATUSES = [
  { value: "new", label: "New", color: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400", icon: FileText },
  { value: "screened", label: "Screened", color: "bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400", icon: Clock },
  { value: "approved", label: "Approved", color: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400", icon: CheckCircle },
  { value: "rejected", label: "Rejected", color: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400", icon: X },
]

function StatusBadge({ status }: { status: string }) {
  const statusConfig = STATUSES.find(s => s.value === status) || STATUSES[0]
  const Icon = statusConfig.icon

  return (
    <span className={`inline-flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium ${statusConfig.color}`}>
      <Icon className="w-3 h-3" />
      {statusConfig.label}
    </span>
  )
}

function EligibilityScore({ score, eligibility }: { score?: number; eligibility?: string }) {
  if (score === undefined) return null

  const scorePercent = Math.round(score * 100)
  const colorClass =
    eligibility === "eligible"
      ? "text-green-600"
      : eligibility === "not_eligible"
      ? "text-red-600"
      : "text-amber-600"

  return (
    <div className="flex items-center gap-2">
      <div className="w-16 h-2 bg-muted rounded-full overflow-hidden">
        <div
          className={`h-full ${eligibility === "eligible" ? "bg-green-500" : eligibility === "not_eligible" ? "bg-red-500" : "bg-amber-500"}`}
          style={{ width: `${scorePercent}%` }}
        />
      </div>
      <span className={`text-sm font-medium ${colorClass}`}>{scorePercent}%</span>
    </div>
  )
}

export default function ApplicationsPage() {
  return (
    <Suspense fallback={
      <div className="p-8 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
      </div>
    }>
      <ApplicationsContent />
    </Suspense>
  )
}

function ApplicationsContent() {
  const searchParams = useSearchParams()
  const statusParam = searchParams.get("status")
  const queryClient = useQueryClient()

  const [searchQuery, setSearchQuery] = useState("")
  const [selectedStatus, setSelectedStatus] = useState<string | null>(statusParam)
  const [selectedApplications, setSelectedApplications] = useState<Set<string>>(new Set())
  const [page, setPage] = useState(1)
  const pageSize = 20

  // Sync URL param with state
  useEffect(() => {
    if (statusParam && statusParam !== selectedStatus) {
      setSelectedStatus(statusParam)
    }
  }, [statusParam])

  // Fetch applications
  const {
    data: applicationsData,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["applications", selectedStatus, searchQuery, page],
    queryFn: () =>
      apiClient.listApplications({
        status: selectedStatus || undefined,
        search: searchQuery || undefined,
        page,
        page_size: pageSize,
      }),
    refetchInterval: 15000,
    staleTime: 5000,
  })

  // Batch review mutation
  const batchReviewMutation = useMutation({
    mutationFn: (data: { decision: "approve" | "reject"; reason?: string }) =>
      apiClient.batchReviewApplications(Array.from(selectedApplications), {
        ...data,
        reviewed_by: "admin", // TODO: Get from auth
      }),
    onSuccess: (data) => {
      toast.success(`Reviewed ${data.processed} applications`)
      setSelectedApplications(new Set())
      queryClient.invalidateQueries({ queryKey: ["applications"] })
      queryClient.invalidateQueries({ queryKey: ["application-stats"] })
    },
    onError: (error: Error) => {
      toast.error(`Batch review failed: ${error.message}`)
    },
  })

  // Delete mutation
  const deleteMutation = useMutation({
    mutationFn: (applicationId: string) => apiClient.deleteApplication(applicationId),
    onSuccess: () => {
      toast.success("Application deleted")
      queryClient.invalidateQueries({ queryKey: ["applications"] })
      queryClient.invalidateQueries({ queryKey: ["application-stats"] })
    },
    onError: (error: Error) => {
      toast.error(`Delete failed: ${error.message}`)
    },
  })

  // Batch delete
  const handleBatchDelete = async () => {
    const ids = Array.from(selectedApplications)
    let deleted = 0
    for (const id of ids) {
      try {
        await apiClient.deleteApplication(id)
        deleted++
      } catch {
        // continue deleting remaining
      }
    }
    toast.success(`Deleted ${deleted} application${deleted !== 1 ? "s" : ""}`)
    setSelectedApplications(new Set())
    queryClient.invalidateQueries({ queryKey: ["applications"] })
    queryClient.invalidateQueries({ queryKey: ["application-stats"] })
  }

  const applications = applicationsData?.data ?? []
  const total = applicationsData?.total ?? 0
  const totalPages = applicationsData?.total_pages ?? 1

  const handleSelectAll = () => {
    if (selectedApplications.size === applications.length) {
      setSelectedApplications(new Set())
    } else {
      setSelectedApplications(new Set(applications.map((a) => a.id)))
    }
  }

  const handleSelectOne = (id: string) => {
    const newSelected = new Set(selectedApplications)
    if (newSelected.has(id)) {
      newSelected.delete(id)
    } else {
      newSelected.add(id)
    }
    setSelectedApplications(newSelected)
  }

  const handleSearch = (value: string) => {
    setSearchQuery(value)
    setPage(1)
  }

  const handleStatusFilter = (status: string | null) => {
    setSelectedStatus(status)
    setPage(1)
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-foreground mb-2">Applications</h1>
          <p className="text-muted-foreground">
            {error
              ? "Error loading applications. Please try again."
              : `Managing ${total} applications`}
          </p>
        </div>
        <Link href="/applications/new">
          <Button className="bg-primary hover:bg-primary/90">
            <FileText className="w-4 h-4 mr-2" />
            New Application
          </Button>
        </Link>
      </div>

      <div className="flex gap-6">
        {/* Sidebar Filters */}
        <Card className="w-64 p-4 h-fit">
          <div className="flex items-center gap-2 mb-4">
            <Filter className="w-4 h-4" />
            <h2 className="font-semibold text-sm">Filters</h2>
          </div>

          {/* Status Filter */}
          <div className="mb-6">
            <h3 className="text-xs font-semibold text-muted-foreground mb-2">STATUS</h3>
            <div className="space-y-1">
              <button
                onClick={() => handleStatusFilter(null)}
                className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-colors ${
                  !selectedStatus ? "bg-primary text-primary-foreground" : "hover:bg-muted"
                }`}
              >
                All Applications ({total})
              </button>
              {STATUSES.map((status) => (
                <button
                  key={status.value}
                  onClick={() => handleStatusFilter(status.value)}
                  className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-colors flex items-center gap-2 ${
                    selectedStatus === status.value ? "bg-primary text-primary-foreground" : "hover:bg-muted"
                  }`}
                >
                  <status.icon className="w-3 h-3" />
                  {status.label}
                </button>
              ))}
            </div>
          </div>

          {/* Search */}
          <div>
            <h3 className="text-xs font-semibold text-muted-foreground mb-2">SEARCH</h3>
            <div className="relative">
              <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <Input
                placeholder="Search by name..."
                value={searchQuery}
                onChange={(e) => handleSearch(e.target.value)}
                className="pl-9"
              />
            </div>
          </div>
        </Card>

        {/* Main Content */}
        <div className="flex-1">
          {/* Bulk Actions Bar */}
          {selectedApplications.size > 0 && (
            <Card className="p-4 mb-4 border-l-4 border-l-primary">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-4">
                  <span className="text-sm font-medium">
                    {selectedApplications.size} application{selectedApplications.size !== 1 ? "s" : ""} selected
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setSelectedApplications(new Set())}
                  >
                    Clear selection
                  </Button>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    onClick={() => batchReviewMutation.mutate({ decision: "approve" })}
                    disabled={batchReviewMutation.isPending}
                    className="bg-green-600 hover:bg-green-700"
                  >
                    {batchReviewMutation.isPending ? (
                      <Loader2 className="w-4 h-4 mr-1 animate-spin" />
                    ) : (
                      <CheckCircle className="w-4 h-4 mr-1" />
                    )}
                    Approve Selected
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => batchReviewMutation.mutate({ decision: "reject" })}
                    disabled={batchReviewMutation.isPending}
                  >
                    {batchReviewMutation.isPending ? (
                      <Loader2 className="w-4 h-4 mr-1 animate-spin" />
                    ) : (
                      <X className="w-4 h-4 mr-1" />
                    )}
                    Reject Selected
                  </Button>
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button size="sm" variant="destructive">
                        <Trash2 className="w-4 h-4 mr-1" />
                        Delete Selected
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Delete Applications</AlertDialogTitle>
                        <AlertDialogDescription>
                          Are you sure you want to delete {selectedApplications.size} application{selectedApplications.size !== 1 ? "s" : ""}? This action cannot be undone.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancel</AlertDialogCancel>
                        <AlertDialogAction
                          onClick={handleBatchDelete}
                          className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                        >
                          Delete
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                </div>
              </div>
            </Card>
          )}

          {/* Applications List */}
          <Card className="overflow-hidden">
            {/* Table Header */}
            <div className="grid grid-cols-[auto_3fr_3fr_2fr_2fr_1fr_auto] gap-4 px-6 py-3 bg-muted/50 border-b border-border text-xs font-semibold text-muted-foreground">
              <div className="flex items-center w-8">
                <input
                  type="checkbox"
                  checked={selectedApplications.size === applications.length && applications.length > 0}
                  onChange={handleSelectAll}
                  className="w-4 h-4 rounded border-border"
                />
              </div>
              <div>Candidate</div>
              <div>Course</div>
              <div>Score</div>
              <div>Status</div>
              <div>Applied</div>
              <div className="w-8"></div>
            </div>

            {/* Table Body */}
            <div>
              {isLoading ? (
                <div className="flex items-center justify-center py-12">
                  <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
                </div>
              ) : applications.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-12">
                  <FileText className="w-12 h-12 text-muted-foreground/50 mb-3" />
                  <p className="text-muted-foreground">No applications found</p>
                  <Link href="/applications/new" className="mt-3">
                    <Button size="sm" variant="outline">
                      Create New Application
                    </Button>
                  </Link>
                </div>
              ) : (
                applications.map((application) => (
                  <div
                    key={application.id}
                    className="grid grid-cols-[auto_3fr_3fr_2fr_2fr_1fr_auto] gap-4 px-6 py-4 border-b border-border last:border-0 items-center hover:bg-muted/50 transition-colors"
                  >
                    <div
                      className="w-8"
                      onClick={(e) => {
                        e.preventDefault()
                        handleSelectOne(application.id)
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={selectedApplications.has(application.id)}
                        onChange={() => handleSelectOne(application.id)}
                        className="w-4 h-4 rounded border-border"
                      />
                    </div>
                    <Link href={`/applications/${application.id}`} className="contents">
                      <div>
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center text-sm font-medium">
                            {application.candidate_name?.charAt(0) || "?"}
                          </div>
                          <div className="min-w-0">
                            <p className="text-sm font-medium text-foreground truncate">
                              {application.candidate_name || "Unknown Candidate"}
                            </p>
                          </div>
                        </div>
                      </div>
                      <div>
                        <p className="text-sm text-foreground">{application.course_name}</p>
                        <p className="text-xs text-muted-foreground">{application.course_code}</p>
                      </div>
                      <div>
                        <EligibilityScore
                          score={application.overall_score}
                          eligibility={application.eligibility}
                        />
                      </div>
                      <div>
                        <StatusBadge status={application.status} />
                      </div>
                      <div>
                        <p className="text-xs text-muted-foreground">
                          {formatDistanceToNow(new Date(application.created_at), { addSuffix: true })}
                        </p>
                      </div>
                    </Link>
                    <div className="w-8">
                      <AlertDialog>
                        <AlertDialogTrigger asChild>
                          <button
                            className="p-1.5 rounded-md text-muted-foreground hover:text-destructive hover:bg-destructive/10 transition-colors"
                            title="Delete application"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </AlertDialogTrigger>
                        <AlertDialogContent>
                          <AlertDialogHeader>
                            <AlertDialogTitle>Delete Application</AlertDialogTitle>
                            <AlertDialogDescription>
                              Are you sure you want to delete the application for{" "}
                              <strong>{application.candidate_name || "this candidate"}</strong>? This action cannot be undone.
                            </AlertDialogDescription>
                          </AlertDialogHeader>
                          <AlertDialogFooter>
                            <AlertDialogCancel>Cancel</AlertDialogCancel>
                            <AlertDialogAction
                              onClick={() => deleteMutation.mutate(application.id)}
                              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                            >
                              Delete
                            </AlertDialogAction>
                          </AlertDialogFooter>
                        </AlertDialogContent>
                      </AlertDialog>
                    </div>
                  </div>
                ))
              )}
            </div>

            {/* Pagination */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between px-6 py-4 border-t border-border">
                <p className="text-sm text-muted-foreground">
                  Showing {(page - 1) * pageSize + 1} to {Math.min(page * pageSize, total)} of {total}
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page === 1}
                  >
                    Previous
                  </Button>
                  <div className="flex items-center gap-1">
                    {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                      const pageNum =
                        totalPages <= 5
                          ? i + 1
                          : page <= 3
                          ? i + 1
                          : page >= totalPages - 2
                          ? totalPages - 4 + i
                          : page - 2 + i
                      return (
                        <Button
                          key={pageNum}
                          size="sm"
                          variant={page === pageNum ? "default" : "outline"}
                          onClick={() => setPage(pageNum)}
                          className="w-8 h-8 p-0"
                        >
                          {pageNum}
                        </Button>
                      )
                    })}
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}
