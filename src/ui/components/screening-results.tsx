"use client"

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { CheckCircle, XCircle, AlertCircle, Download, RefreshCw, Clock } from "lucide-react"
import type { ScreeningResult } from "@/lib/api-client"

interface ScreeningResultsProps {
  result: ScreeningResult
  onReset: () => void
}

export default function ScreeningResults({ result, onReset }: ScreeningResultsProps) {
  const getEligibilityColor = () => {
    switch (result.eligibility) {
      case "eligible":
        return "bg-green-100 text-green-800 border-green-200"
      case "not_eligible":
        return "bg-red-100 text-red-800 border-red-200"
      case "requires_review":
        return "bg-yellow-100 text-yellow-800 border-yellow-200"
    }
  }

  const getStatusIcon = (status: string) => {
    switch (status) {
      case "matched":
        return <CheckCircle className="w-5 h-5 text-green-500" />
      case "not_matched":
        return <XCircle className="w-5 h-5 text-red-500" />
      case "partially_matched":
        return <AlertCircle className="w-5 h-5 text-yellow-500" />
      default:
        return <AlertCircle className="w-5 h-5 text-gray-400" />
    }
  }

  const getCategoryColor = (category: string) => {
    switch (category) {
      case "education":
        return "bg-blue-50 text-blue-700 border-blue-200"
      case "experience":
        return "bg-green-50 text-green-700 border-green-200"
      case "certifications":
        return "bg-purple-50 text-purple-700 border-purple-200"
      case "skills":
        return "bg-orange-50 text-orange-700 border-orange-200"
      default:
        return "bg-gray-50 text-gray-700 border-gray-200"
    }
  }

  const getScoreColor = (score: number) => {
    if (score >= 0.7) return "text-green-600"
    if (score >= 0.5) return "text-yellow-600"
    return "text-red-600"
  }

  const formatScore = (score: number) => {
    return Math.round(score * 100)
  }

  return (
    <div className="space-y-6">
      {/* Overall Result Card */}
      <Card className={`border-2 ${getEligibilityColor()}`}>
        <CardHeader>
          <div className="flex items-start justify-between">
            <div className="space-y-2">
              <div className="flex items-center gap-3">
                {result.eligibility === "eligible" && <CheckCircle className="w-8 h-8 text-green-600" />}
                {result.eligibility === "not_eligible" && <XCircle className="w-8 h-8 text-red-600" />}
                {result.eligibility === "requires_review" && <AlertCircle className="w-8 h-8 text-yellow-600" />}
                <div>
                  <CardTitle className="text-2xl">
                    {result.eligibility === "eligible" && "Eligible for Enrollment"}
                    {result.eligibility === "not_eligible" && "Not Eligible"}
                    {result.eligibility === "requires_review" && "Requires Review"}
                  </CardTitle>
                  <CardDescription className="text-base mt-1">
                    {result.course_name} ({result.course_id})
                  </CardDescription>
                </div>
              </div>
              <div className="flex items-center gap-4 pt-2">
                <div className="text-center">
                  <div className={`text-4xl font-bold ${getScoreColor(result.overall_score)}`}>
                    {formatScore(result.overall_score)}%
                  </div>
                  <div className="text-sm text-muted-foreground">Match Score</div>
                </div>
                {result.metadata.processing_time_seconds && (
                  <div className="text-center text-sm text-muted-foreground">
                    <Clock className="w-4 h-4 inline mr-1" />
                    {Math.round(result.metadata.processing_time_seconds)}s processing time
                  </div>
                )}
              </div>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {result.summary && (
            <div className="bg-white/50 rounded-lg p-4 border">
              <p className="text-sm font-medium text-muted-foreground mb-1">Summary</p>
              <p className="text-sm">{result.summary}</p>
            </div>
          )}

          <div className="grid md:grid-cols-2 gap-4">
            {result.strengths.length > 0 && (
              <div className="bg-green-50 rounded-lg p-4 border border-green-200">
                <p className="text-sm font-semibold text-green-800 mb-2">Strengths</p>
                <ul className="text-sm text-green-700 space-y-1">
                  {result.strengths.map((strength, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <CheckCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
                      <span>{strength}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {result.gaps.length > 0 && (
              <div className="bg-orange-50 rounded-lg p-4 border border-orange-200">
                <p className="text-sm font-semibold text-orange-800 mb-2">Areas for Improvement</p>
                <ul className="text-sm text-orange-700 space-y-1">
                  {result.gaps.map((gap, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
                      <span>{gap}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {result.recommendation && (
            <div className="bg-white/50 rounded-lg p-4 border">
              <p className="text-sm font-medium text-muted-foreground mb-1">Recommendation</p>
              <p className="text-sm">{result.recommendation}</p>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Criteria Breakdown */}
      <Card>
        <CardHeader>
          <CardTitle>Detailed Criteria Assessment</CardTitle>
          <CardDescription>
            Per-criterion evaluation with reasoning and evidence from the CV
          </CardDescription>
        </CardHeader>

        <CardContent>
          <div className="space-y-4">
            {result.criteria_results.map((criterion, idx) => (
              <div
                key={idx}
                className="border rounded-lg p-4 space-y-3 hover:bg-accent/50 transition-colors"
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <Badge variant="outline" className={getCategoryColor(criterion.criterion_category)}>
                        {criterion.criterion_category}
                      </Badge>
                      {criterion.required && (
                        <Badge variant="destructive" className="text-xs">
                          Required
                        </Badge>
                      )}
                    </div>
                    <h4 className="font-semibold">{criterion.criterion_name}</h4>
                  </div>
                  <div className="flex items-center gap-2">
                    {getStatusIcon(criterion.status)}
                    <span className="text-sm font-medium capitalize">{criterion.status.replace("_", " ")}</span>
                    <Badge variant="outline" className="ml-2">
                      {formatScore(criterion.confidence * 100)}% confidence
                    </Badge>
                  </div>
                </div>

                <div className="grid md:grid-cols-2 gap-4 text-sm">
                  <div>
                    <p className="text-muted-foreground mb-1">Requirement:</p>
                    <p className="font-medium">{criterion.requirement}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground mb-1">Candidate Evidence:</p>
                    <p className="font-medium">{criterion.candidate_evidence}</p>
                  </div>
                </div>

                <div className="bg-muted/50 rounded p-3">
                  <p className="text-xs text-muted-foreground mb-1">AI Reasoning:</p>
                  <p className="text-sm">{criterion.reasoning}</p>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Actions */}
      <div className="flex gap-3">
        <Button variant="outline" onClick={onReset} className="flex-1">
          <RefreshCw className="w-4 h-4 mr-2" />
          Screen Another CV
        </Button>
        <Button className="flex-1">
          <Download className="w-4 h-4 mr-2" />
          Download Report
        </Button>
      </div>
    </div>
  )
}
