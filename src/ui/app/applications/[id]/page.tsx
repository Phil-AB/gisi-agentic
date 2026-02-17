"use client"

import { useState } from "react"
import { useParams, useRouter } from "next/navigation"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import {
  ArrowLeft,
  CheckCircle,
  XCircle,
  AlertCircle,
  FileText,
  GraduationCap,
  Loader2,
  Clock,
  Download,
  User,
  Mail,
  Building,
  Calendar,
  Trash2,
} from "lucide-react"
import Link from "next/link"
import { formatDistanceToNow } from "date-fns"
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
const STATUS_CONFIG: Record<
  string,
  { color: string; icon: typeof CheckCircle; label: string }
> = {
  new: { color: "bg-blue-100 text-blue-700 dark:bg-blue-900/30", icon: FileText, label: "New" },
  screened: { color: "bg-amber-100 text-amber-700 dark:bg-amber-900/30", icon: Clock, label: "Screened" },
  approved: { color: "bg-green-100 text-green-700 dark:bg-green-900/30", icon: CheckCircle, label: "Approved" },
  rejected: { color: "bg-red-100 text-red-700 dark:bg-red-900/30", icon: XCircle, label: "Rejected" },
}

function CriterionCard({ criterion }: { criterion: any }) {
  const statusConfig: Record<string, { color: string; icon: typeof CheckCircle; label: string }> = {
    matched: { color: "text-green-600", icon: CheckCircle, label: "Matched" },
    partially_matched: { color: "text-amber-600", icon: AlertCircle, label: "Partially Matched" },
    not_matched: { color: "text-red-600", icon: XCircle, label: "Not Matched" },
    not_applicable: { color: "text-gray-600", icon: Clock, label: "N/A" },
  }

  const config = statusConfig[criterion.status] || statusConfig.not_matched
  const Icon = config.icon

  return (
    <Card className={`p-4 ${criterion.required ? "border-l-4 border-l-primary" : ""}`}>
      <div className="flex items-start justify-between mb-2">
        <div className="flex-1">
          <div className="flex items-center gap-2 mb-1">
            <h4 className="font-medium text-foreground">{criterion.criterion_name}</h4>
            <span className={`text-xs px-2 py-0.5 rounded ${criterion.required ? "bg-primary/10 text-primary" : "bg-muted text-muted-foreground"}`}>
              {criterion.required ? "Required" : "Preferred"}
            </span>
          </div>
          <p className="text-sm text-muted-foreground">{criterion.requirement}</p>
        </div>
        <div className={`flex items-center gap-1 text-xs font-medium ${config.color}`}>
          <Icon className="w-3 h-3" />
          {config.label}
        </div>
      </div>
      <p className="text-sm text-foreground mb-2">
        <strong>Candidate:</strong> {criterion.candidate_evidence}
      </p>
      {criterion.reasoning && (
        <p className="text-xs text-muted-foreground">
          <strong>Reasoning:</strong> {criterion.reasoning}
        </p>
      )}
      {criterion.confidence !== undefined && (
        <div className="mt-2 flex items-center gap-2">
          <div className="flex-1 h-1.5 bg-muted rounded-full overflow-hidden">
            <div
              className={`h-full ${criterion.status === "matched" ? "bg-green-500" : criterion.status === "partially_matched" ? "bg-amber-500" : "bg-red-500"}`}
              style={{ width: `${Math.round(criterion.confidence * 100)}%` }}
            />
          </div>
          <span className="text-xs text-muted-foreground">{Math.round(criterion.confidence * 100)}% confidence</span>
        </div>
      )}
    </Card>
  )
}

export default function ApplicationDetailPage() {
  const params = useParams()
  const router = useRouter()
  const queryClient = useQueryClient()
  const applicationId = params.id as string

  const [reviewDecision, setReviewDecision] = useState<"approve" | "reject" | "request_info">("approve")
  const [reviewReason, setReviewReason] = useState("")
  const [submittingReview, setSubmittingReview] = useState(false)

  // Fetch application details
  const {
    data: application,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["application", applicationId],
    queryFn: () => apiClient.getApplication(applicationId),
    refetchInterval: (data) => (data?.status === "screened" || data?.status === "pending_review" ? 10000 : false),
  })

  // Review mutation
  const reviewMutation = useMutation({
    mutationFn: (data: { decision: "approve" | "reject" | "request_info"; reason?: string }) =>
      apiClient.reviewApplication(applicationId, {
        ...data,
        reviewed_by: "admin", // TODO: Get from auth
      }),
    onSuccess: (data) => {
      toast.success(data.message)
      queryClient.invalidateQueries({ queryKey: ["application", applicationId] })
      queryClient.invalidateQueries({ queryKey: ["applications"] })
      queryClient.invalidateQueries({ queryKey: ["application-stats"] })
    },
    onError: (error: Error) => {
      toast.error(`Review failed: ${error.message}`)
    },
  })

  // Delete mutation
  const deleteMutation = useMutation({
    mutationFn: () => apiClient.deleteApplication(applicationId),
    onSuccess: () => {
      toast.success("Application deleted")
      queryClient.invalidateQueries({ queryKey: ["applications"] })
      queryClient.invalidateQueries({ queryKey: ["application-stats"] })
      router.push("/applications")
    },
    onError: (error: Error) => {
      toast.error(`Delete failed: ${error.message}`)
    },
  })

  const handleReviewSubmit = () => {
    setSubmittingReview(true)
    reviewMutation.mutate(
      { decision: reviewDecision, reason: reviewReason || undefined },
      {
        onSettled: () => setSubmittingReview(false),
      }
    )
  }

  if (isLoading) {
    return (
      <div className="p-8 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (error || !application) {
    return (
      <div className="p-8">
        <div className="max-w-md mx-auto text-center">
          <AlertCircle className="w-12 h-12 text-destructive mx-auto mb-4" />
          <h2 className="text-xl font-bold text-foreground mb-2">Application Not Found</h2>
          <p className="text-muted-foreground mb-4">
            {error instanceof Error ? error.message : "The application you're looking for doesn't exist."}
          </p>
          <Link href="/applications">
            <Button>Back to Applications</Button>
          </Link>
        </div>
      </div>
    )
  }

  const statusConfig = STATUS_CONFIG[application.status] || STATUS_CONFIG.new
  const StatusIcon = statusConfig.icon

  // Group criteria by category
  const criteriaByCategory = application.criteria_results?.reduce((acc: Record<string, any[]>, c) => {
    if (!acc[c.criterion_category]) acc[c.criterion_category] = []
    acc[c.criterion_category].push(c)
    return acc
  }, {}) ?? {}

  return (
    <div className="p-8 max-w-6xl mx-auto">
      {/* Header */}
      <div className="mb-6 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Link href="/applications">
            <Button variant="ghost" size="sm">
              <ArrowLeft className="w-4 h-4 mr-1" />
              Back
            </Button>
          </Link>
          <div>
            <h1 className="text-2xl font-bold text-foreground">{application.candidate_name}</h1>
            <p className="text-sm text-muted-foreground">
              Application {application.id.slice(0, 8)}... • Applied{" "}
              {formatDistanceToNow(new Date(application.created_at), { addSuffix: true })}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className={`inline-flex items-center gap-1 px-3 py-1 rounded-full text-sm font-medium ${statusConfig.color}`}>
            <StatusIcon className="w-4 h-4" />
            {statusConfig.label}
          </span>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="destructive" size="sm">
                <Trash2 className="w-4 h-4 mr-1" />
                Delete
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Delete Application</AlertDialogTitle>
                <AlertDialogDescription>
                  Are you sure you want to delete the application for{" "}
                  <strong>{application.candidate_name}</strong>? This action cannot be undone.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction
                  onClick={() => deleteMutation.mutate()}
                  className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                >
                  {deleteMutation.isPending ? (
                    <Loader2 className="w-4 h-4 mr-1 animate-spin" />
                  ) : null}
                  Delete
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main Content */}
        <div className="lg:col-span-2 space-y-6">
          {/* AI Screening Result */}
          {application.eligibility && (
            <Card className={`p-6 border-l-4 ${
              application.eligibility === "eligible"
                ? "border-l-green-500"
                : application.eligibility === "not_eligible"
                ? "border-l-red-500"
                : "border-l-amber-500"
            }`}>
              <div className="flex items-start justify-between mb-4">
                <div>
                  <h2 className="text-lg font-bold text-foreground mb-1">AI Screening Result</h2>
                  <p className="text-sm text-muted-foreground">
                    Course: {application.course_name} ({application.course_code})
                  </p>
                </div>
                {application.overall_score !== undefined && (
                  <div className="text-right">
                    <div className="text-3xl font-bold text-foreground">
                      {Math.round(application.overall_score * 100)}%
                    </div>
                    <p className="text-xs text-muted-foreground">Match Score</p>
                  </div>
                )}
              </div>

              {application.summary && (
                <p className="text-sm text-foreground mb-4">{application.summary}</p>
              )}

              {application.recommendation && (
                <div className={`p-3 rounded-lg ${
                  application.eligibility === "eligible"
                    ? "bg-green-50 dark:bg-green-900/20"
                    : application.eligibility === "not_eligible"
                    ? "bg-red-50 dark:bg-red-900/20"
                    : "bg-amber-50 dark:bg-amber-900/20"
                }`}>
                  <p className="text-sm font-medium text-foreground">{application.recommendation}</p>
                </div>
              )}
            </Card>
          )}

          {/* Criteria Results by Category */}
          {Object.keys(criteriaByCategory).length > 0 && (
            <div className="space-y-6">
              {Object.entries(criteriaByCategory).map(([category, criteria]: [string, any]) => (
                <Card key={category} className="p-6">
                  <h3 className="text-lg font-bold text-foreground mb-4 capitalize">
                    {category.replace("_", " ")}
                  </h3>
                  <div className="grid gap-3">
                    {criteria.map((criterion: any) => (
                      <CriterionCard key={criterion.criterion_name} criterion={criterion} />
                    ))}
                  </div>
                </Card>
              ))}
            </div>
          )}

          {/* Strengths and Gaps */}
          {(application.strengths?.length || application.gaps?.length) && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {application.strengths && application.strengths.length > 0 && (
                <Card className="p-6">
                  <h3 className="text-lg font-bold text-foreground mb-3 flex items-center gap-2">
                    <CheckCircle className="w-5 h-5 text-green-600" />
                    Strengths
                  </h3>
                  <ul className="space-y-2">
                    {application.strengths.map((strength, i) => (
                      <li key={i} className="text-sm text-foreground flex items-start gap-2">
                        <div className="w-1.5 h-1.5 rounded-full bg-green-500 mt-1.5 flex-shrink-0" />
                        {strength}
                      </li>
                    ))}
                  </ul>
                </Card>
              )}
              {application.gaps && application.gaps.length > 0 && (
                <Card className="p-6">
                  <h3 className="text-lg font-bold text-foreground mb-3 flex items-center gap-2">
                    <AlertCircle className="w-5 h-5 text-amber-600" />
                    Areas for Improvement
                  </h3>
                  <ul className="space-y-2">
                    {application.gaps.map((gap, i) => (
                      <li key={i} className="text-sm text-foreground flex items-start gap-2">
                        <div className="w-1.5 h-1.5 rounded-full bg-amber-500 mt-1.5 flex-shrink-0" />
                        {gap}
                      </li>
                    ))}
                  </ul>
                </Card>
              )}
            </div>
          )}
        </div>

        {/* Sidebar */}
        <div className="space-y-6">
          {/* Admin Review Actions */}
          {(application.status === "screened" || application.status === "pending_review") && (
            <Card className="p-6">
              <h2 className="text-lg font-bold text-foreground mb-4">Admin Review</h2>

              {application.eligibility && (
                <div className={`p-3 rounded-lg mb-4 ${
                  application.eligibility === "eligible"
                    ? "bg-green-50 dark:bg-green-900/20"
                    : application.eligibility === "not_eligible"
                    ? "bg-red-50 dark:bg-red-900/20"
                    : "bg-amber-50 dark:bg-amber-900/20"
                }`}>
                  <p className="text-xs text-muted-foreground mb-1">AI Recommendation</p>
                  <p className="text-sm font-medium text-foreground capitalize">
                    {application.eligibility.replace("_", " ")}
                  </p>
                </div>
              )}

              <div className="space-y-3">
                <Label>Decision</Label>
                <div className="grid gap-2">
                  <Button
                    variant={reviewDecision === "approve" ? "default" : "outline"}
                    onClick={() => setReviewDecision("approve")}
                    className="justify-start"
                  >
                    <CheckCircle className="w-4 h-4 mr-2" />
                    Approve Application
                  </Button>
                  <Button
                    variant={reviewDecision === "request_info" ? "default" : "outline"}
                    onClick={() => setReviewDecision("request_info")}
                    className="justify-start"
                  >
                    <AlertCircle className="w-4 h-4 mr-2" />
                    Request More Info
                  </Button>
                  <Button
                    variant={reviewDecision === "reject" ? "destructive" : "outline"}
                    onClick={() => setReviewDecision("reject")}
                    className="justify-start"
                  >
                    <XCircle className="w-4 h-4 mr-2" />
                    Reject Application
                  </Button>
                </div>
              </div>

              <div className="mt-4">
                <Label htmlFor="reason">Reason (Optional)</Label>
                <Textarea
                  id="reason"
                  placeholder="Provide a reason for this decision..."
                  value={reviewReason}
                  onChange={(e) => setReviewReason(e.target.value)}
                  className="mt-1"
                  rows={3}
                />
              </div>

              <Button
                className="w-full mt-4"
                onClick={handleReviewSubmit}
                disabled={submittingReview || reviewMutation.isPending}
              >
                {submittingReview || reviewMutation.isPending ? (
                  <>
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                    Submitting...
                  </>
                ) : (
                  "Submit Review"
                )}
              </Button>
            </Card>
          )}

          {/* Candidate Info */}
          {application.extracted_cv && (
            <Card className="p-6">
              <h2 className="text-lg font-bold text-foreground mb-4">Extracted Information</h2>
              <div className="space-y-3 text-sm">
                {application.extracted_cv.candidate_name && (
                  <div className="flex items-center gap-2">
                    <User className="w-4 h-4 text-muted-foreground" />
                    <span className="text-foreground">{application.extracted_cv.candidate_name}</span>
                  </div>
                )}
                {application.email && (
                  <div className="flex items-center gap-2">
                    <Mail className="w-4 h-4 text-muted-foreground" />
                    <span className="text-foreground">{application.email}</span>
                  </div>
                )}
                {application.extracted_cv.education && (
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <GraduationCap className="w-4 h-4 text-muted-foreground" />
                      <span className="font-medium text-foreground">Education</span>
                    </div>
                    <p className="text-muted-foreground ml-6">{application.extracted_cv.education}</p>
                  </div>
                )}
                {application.extracted_cv.experience && (
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <Building className="w-4 h-4 text-muted-foreground" />
                      <span className="font-medium text-foreground">Experience</span>
                    </div>
                    <p className="text-muted-foreground ml-6">{application.extracted_cv.experience}</p>
                  </div>
                )}
              </div>

              <div className="mt-4 pt-4 border-t border-border">
                <Button variant="outline" size="sm" className="w-full">
                  <Download className="w-4 h-4 mr-2" />
                  View Original CV
                </Button>
              </div>
            </Card>
          )}

          {/* Review History */}
          {application.reviewed_by && (
            <Card className="p-6">
              <h2 className="text-sm font-bold text-foreground mb-3">Review History</h2>
              <div className="text-sm">
                <p className="text-foreground">Reviewed by: <span className="font-medium">{application.reviewed_by}</span></p>
                {application.reviewed_at && (
                  <p className="text-muted-foreground">
                    {formatDistanceToNow(new Date(application.reviewed_at), { addSuffix: true })}
                  </p>
                )}
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
