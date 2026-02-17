"use client"

import { useState, useEffect } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { CheckCircle, XCircle, AlertCircle, Search, Clock } from "lucide-react"
import { apiClient, type ScreeningResult } from "@/lib/api-client"
import { toast } from "sonner"
import ScreeningResults from "@/components/screening-results"

export default function ScreeningHistory() {
  const [documentId, setDocumentId] = useState("")
  const [searching, setSearching] = useState(false)
  const [results, setResults] = useState<ScreeningResult[]>([])
  const [selectedResult, setSelectedResult] = useState<ScreeningResult | null>(null)
  const [loading, setLoading] = useState(false)

  const handleSearch = async () => {
    if (!documentId.trim()) return

    setSearching(true)
    setSelectedResult(null)

    try {
      const history = await apiClient.getDocumentScreeningHistory?.(documentId) || []
      setResults(history)

      if (history.length === 0) {
        toast.info("No screening results found for this document")
      } else {
        toast.success(`Found ${history.length} screening result(s)`)
      }
    } catch (error) {
      console.error("Failed to fetch screening history:", error)
      toast.error("Failed to fetch screening history")
    } finally {
      setSearching(false)
    }
  }

  const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleString()
  }

  const getEligibilityIcon = (eligibility: string) => {
    switch (eligibility) {
      case "eligible":
        return <CheckCircle className="w-5 h-5 text-green-500" />
      case "not_eligible":
        return <XCircle className="w-5 h-5 text-red-500" />
      case "requires_review":
        return <AlertCircle className="w-5 h-5 text-yellow-500" />
    }
  }

  const getEligibilityColor = (eligibility: string) => {
    switch (eligibility) {
      case "eligible":
        return "bg-green-100 text-green-800 border-green-200"
      case "not_eligible":
        return "bg-red-100 text-red-800 border-red-200"
      case "requires_review":
        return "bg-yellow-100 text-yellow-800 border-yellow-200"
    }
  }

  if (selectedResult) {
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => setSelectedResult(null)}>
          ← Back to Results
        </Button>
        <ScreeningResults result={selectedResult} onReset={() => setSelectedResult(null)} />
      </div>
    )
  }

  return (
    <div className="p-8 max-w-6xl mx-auto">
      <div className="mb-8">
        <h1 className="text-4xl font-bold text-foreground mb-2">Screening History</h1>
        <p className="text-muted-foreground">
          View past screening evaluations for any document.
        </p>
      </div>

      {/* Search */}
      <Card className="p-6 mb-6">
        <div className="flex gap-4">
          <div className="flex-1">
            <Label htmlFor="document-search">Document ID</Label>
            <Input
              id="document-search"
              placeholder="Enter document ID (UUID)"
              value={documentId}
              onChange={(e) => setDocumentId(e.target.value)}
              onKeyPress={(e) => e.key === "Enter" && handleSearch()}
            />
          </div>
          <div className="flex items-end">
            <Button onClick={handleSearch} disabled={searching}>
              {searching ? (
                <>
                  <Clock className="w-4 h-4 mr-2 animate-spin" />
                  Searching...
                </>
              ) : (
                <>
                  <Search className="w-4 h-4 mr-2" />
                  Search
                </>
              )}
            </Button>
          </div>
        </div>
      </Card>

      {/* Results */}
      {results.length > 0 && (
        <div className="space-y-4">
          <h2 className="text-xl font-semibold">
            {results.length} Screening Result{results.length > 1 ? "s" : ""} Found
          </h2>

          {results.map((result) => (
            <Card
              key={result.screening_id}
              className="cursor-pointer hover:shadow-md transition-shadow"
              onClick={() => setSelectedResult(result)}
            >
              <CardContent className="p-6">
                <div className="flex items-start justify-between">
                  <div className="flex-1 space-y-3">
                    <div className="flex items-center gap-3">
                      {getEligibilityIcon(result.eligibility)}
                      <div>
                        <h3 className="font-semibold text-lg">{result.course_name}</h3>
                        <p className="text-sm text-muted-foreground">
                          {result.course_code} • Screened: {formatDate(result.created_at)}
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-4">
                      <div className="text-center">
                        <div className="text-2xl font-bold">
                          {Math.round(result.overall_score * 100)}%
                        </div>
                        <div className="text-xs text-muted-foreground">Match Score</div>
                      </div>

                      <Badge className={getEligibilityColor(result.eligibility)} variant="outline">
                        {result.eligibility.replace("_", " ")}
                      </Badge>

                      {result.metadata?.review_status && (
                        <Badge variant="outline">
                          Review: {result.metadata.review_status}
                        </Badge>
                      )}
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
