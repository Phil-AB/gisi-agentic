"use client"

import { useState, useCallback } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Upload, FileText, CheckCircle, XCircle, AlertCircle, Loader2, GraduationCap } from "lucide-react"
import { apiClient, type CourseInfo, type ScreeningResult } from "@/lib/api-client"
import { toast } from "sonner"
import ScreeningResults from "@/components/screening-results"

export default function ScreeningForm() {
  const [step, setStep] = useState<"upload" | "course" | "results">("upload")
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [documentId, setDocumentId] = useState<string | null>(null)
  const [courses, setCourses] = useState<CourseInfo[]>([])
  const [selectedCourse, setSelectedCourse] = useState<CourseInfo | null>(null)
  const [loadingCourses, setLoadingCourses] = useState(false)
  const [evaluating, setEvaluating] = useState(false)
  const [result, setResult] = useState<ScreeningResult | null>(null)

  // Load courses on mount
  useState(() => {
    const loadCourses = async () => {
      setLoadingCourses(true)
      try {
        const courseList = await apiClient.listCourses()
        setCourses(courseList)
      } catch (error) {
        console.error("Failed to load courses:", error)
        toast.error("Failed to load available courses")
      } finally {
        setLoadingCourses(false)
      }
    }
    loadCourses()
  })

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    const droppedFile = e.dataTransfer.files[0]
    if (droppedFile && droppedFile.type === "application/pdf") {
      setFile(droppedFile)
    } else {
      toast.error("Please upload a PDF file")
    }
  }, [])

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFile = e.target.files?.[0]
    if (selectedFile) {
      if (selectedFile.type === "application/pdf") {
        setFile(selectedFile)
      } else {
        toast.error("Please upload a PDF file")
      }
    }
  }

  const handleUpload = async () => {
    if (!file) return

    setUploading(true)
    try {
      const response = await apiClient.uploadDocument(file, "cv", {
        documentName: file.name
      })
      setDocumentId(response.document_id)
      setStep("course")
      toast.success("CV uploaded successfully")
    } catch (error) {
      console.error("Upload failed:", error)
      toast.error("Failed to upload CV")
    } finally {
      setUploading(false)
    }
  }

  const handleEvaluate = async () => {
    if (!documentId || !selectedCourse) return

    setEvaluating(true)
    try {
      const screeningResult = await apiClient.evaluateScreening(documentId, selectedCourse.course_id)
      setResult(screeningResult)
      setStep("results")
      toast.success("Screening completed successfully")
    } catch (error) {
      console.error("Screening failed:", error)
      toast.error("Failed to evaluate CV against course criteria")
    } finally {
      setEvaluating(false)
    }
  }

  const handleReset = () => {
    setStep("upload")
    setFile(null)
    setDocumentId(null)
    setSelectedCourse(null)
    setResult(null)
  }

  const getEligibilityIcon = () => {
    if (!result) return null
    switch (result.eligibility) {
      case "eligible":
        return <CheckCircle className="w-12 h-12 text-green-500" />
      case "not_eligible":
        return <XCircle className="w-12 h-12 text-red-500" />
      case "requires_review":
        return <AlertCircle className="w-12 h-12 text-yellow-500" />
    }
  }

  return (
    <div className="p-8 max-w-6xl mx-auto">
      <div className="mb-8">
        <h1 className="text-4xl font-bold text-foreground mb-2">CV Screening</h1>
        <p className="text-muted-foreground">
          Upload a CV and evaluate it against course eligibility criteria using AI-powered analysis.
        </p>
      </div>

      {step === "upload" && (
        <div className="space-y-6">
          <Card className="p-8">
            <CardHeader className="px-0 pt-0">
              <CardTitle className="flex items-center gap-2">
                <FileText className="w-6 h-6" />
                Upload CV/Resume
              </CardTitle>
              <CardDescription>
                Upload a candidate's CV in PDF format for screening against course requirements.
              </CardDescription>
            </CardHeader>

            <CardContent className="px-0 space-y-6">
              <div
                onDrop={handleDrop}
                onDragOver={(e) => e.preventDefault()}
                className="border-2 border-dashed border-border rounded-lg p-12 text-center hover:border-primary/50 transition-colors cursor-pointer"
                onClick={() => document.getElementById("cv-upload")?.click()}
              >
                {file ? (
                  <div className="space-y-3">
                    <FileText className="w-16 h-16 mx-auto text-primary" />
                    <p className="text-lg font-medium">{file.name}</p>
                    <p className="text-sm text-muted-foreground">
                      {(file.size / 1024).toFixed(2)} KB
                    </p>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={(e) => {
                        e.stopPropagation()
                        setFile(null)
                      }}
                    >
                      Remove
                    </Button>
                  </div>
                ) : (
                  <div className="space-y-3">
                    <Upload className="w-16 h-16 mx-auto text-muted-foreground" />
                    <p className="text-lg font-medium">
                      Drag and drop your CV here
                    </p>
                    <p className="text-sm text-muted-foreground">
                      or click to browse
                    </p>
                    <p className="text-xs text-muted-foreground">
                      PDF files only, max 50MB
                    </p>
                  </div>
                )}
                <input
                  id="cv-upload"
                  type="file"
                  accept=".pdf"
                  onChange={handleFileSelect}
                  className="hidden"
                />
              </div>

              <Button
                size="lg"
                className="w-full"
                disabled={!file || uploading}
                onClick={handleUpload}
              >
                {uploading ? (
                  <>
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                    Uploading and Extracting...
                  </>
                ) : (
                  <>
                    <Upload className="w-4 h-4 mr-2" />
                    Upload CV
                  </>
                )}
              </Button>
            </CardContent>
          </Card>
        </div>
      )}

      {step === "course" && (
        <div className="space-y-6">
          <Card className="p-6">
            <CardHeader className="px-0 pt-0">
              <CardTitle className="flex items-center gap-2">
                <GraduationCap className="w-6 h-6" />
                Select Course
              </CardTitle>
              <CardDescription>
                Choose a course to evaluate the candidate's eligibility.
              </CardDescription>
            </CardHeader>

            <CardContent className="px-0 space-y-4">
              {loadingCourses ? (
                <div className="flex items-center justify-center py-8">
                  <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
                </div>
              ) : (
                <div className="grid gap-4">
                  {courses.map((course) => (
                    <Card
                      key={course.course_id}
                      className={`cursor-pointer transition-all ${
                        selectedCourse?.course_id === course.course_id
                          ? "ring-2 ring-primary bg-primary/5"
                          : "hover:bg-accent"
                      }`}
                      onClick={() => setSelectedCourse(course)}
                    >
                      <CardContent className="p-4">
                        <div className="flex items-start justify-between">
                          <div className="flex-1">
                            <div className="flex items-center gap-2 mb-1">
                              <h3 className="font-semibold text-lg">{course.name}</h3>
                              <span className="text-xs bg-secondary text-secondary-foreground px-2 py-0.5 rounded">
                                {course.code}
                              </span>
                            </div>
                            <p className="text-sm text-muted-foreground mb-3">
                              {course.description}
                            </p>
                            <div className="flex flex-wrap gap-2 text-xs">
                              {course.criteria_summary.education?.minimum_level && (
                                <span className="bg-blue-100 text-blue-700 px-2 py-1 rounded">
                                  Education: {course.criteria_summary.education.minimum_level}
                                </span>
                              )}
                              {course.criteria_summary.experience?.minimum_years && (
                                <span className="bg-green-100 text-green-700 px-2 py-1 rounded">
                                  {course.criteria_summary.experience.minimum_years}+ years experience
                                </span>
                              )}
                              {course.criteria_summary.skills?.required && (
                                <span className="bg-purple-100 text-purple-700 px-2 py-1 rounded">
                                  Skills required
                                </span>
                              )}
                            </div>
                          </div>
                          <div className="ml-4">
                            {selectedCourse?.course_id === course.course_id ? (
                              <CheckCircle className="w-6 h-6 text-primary" />
                            ) : (
                              <div className="w-6 h-6 rounded-full border-2 border-border" />
                            )}
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              )}

              <div className="flex gap-3 pt-4">
                <Button
                  variant="outline"
                  onClick={handleReset}
                  className="flex-1"
                >
                  Back
                </Button>
                <Button
                  size="lg"
                  disabled={!selectedCourse || evaluating}
                  onClick={handleEvaluate}
                  className="flex-1"
                >
                  {evaluating ? (
                    <>
                      <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                      Evaluating...
                    </>
                  ) : (
                    <>
                      <GraduationCap className="w-4 h-4 mr-2" />
                      Evaluate Eligibility
                    </>
                  )}
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {step === "results" && result && (
        <div className="space-y-6">
          <ScreeningResults result={result} onReset={handleReset} />
        </div>
      )}
    </div>
  )
}
