"use client"

import { useState, useCallback, useEffect } from "react"
import { useRouter } from "next/navigation"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Upload, FileText, CheckCircle, Loader2, ArrowLeft, GraduationCap, User, Mail, Edit } from "lucide-react"
import Link from "next/link"
import { useQuery } from "@tanstack/react-query"
import { apiClient, type CourseInfo } from "@/lib/api-client"
import { toast } from "sonner"

export default function NewApplicationPage() {
  const router = useRouter()
  const [step, setStep] = useState<"upload" | "confirm" | "course" | "processing">("upload")
  const [file, setFile] = useState<File | null>(null)
  const [selectedCourse, setSelectedCourse] = useState<CourseInfo | null>(null)
  const [uploading, setUploading] = useState(false)
  const [extractedData, setExtractedData] = useState<{
    candidate_name: string
    email: string
    document_id: string
  } | null>(null)
  const [editingName, setEditingName] = useState(false)
  const [editingEmail, setEditingEmail] = useState(false)
  const [editedName, setEditedName] = useState("")
  const [editedEmail, setEditedEmail] = useState("")

  // Load courses
  const { data: courses, isLoading: coursesLoading } = useQuery({
    queryKey: ["courses"],
    queryFn: () => apiClient.listCourses(),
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

  const handleUploadAndExtract = async () => {
    if (!file) return

    setUploading(true)
    try {
      // Step 1: Upload CV (extraction starts in background)
      const uploadResponse = await apiClient.uploadDocument(file, "cv", {
        documentName: file.name
      })

      // Step 2: Poll until extraction is complete
      const maxAttempts = 30
      const pollInterval = 1000 // 1 second
      let documentData: any = null

      for (let attempt = 0; attempt < maxAttempts; attempt++) {
        const doc = await apiClient.getDocument(uploadResponse.document_id)

        if (doc.extraction_status === "complete" || doc.extraction_status === "failed") {
          documentData = doc
          break
        }

        // Wait before next poll
        await new Promise((resolve) => setTimeout(resolve, pollInterval))
      }

      if (!documentData || documentData.extraction_status === "failed") {
        throw new Error("CV extraction failed or timed out. Please try again.")
      }

      // Step 3: Read extracted fields
      const getFieldValue = (field: any): string => {
        if (!field) return ""
        if (typeof field === "string") return field
        if (field?.value) return field.value
        return ""
      }

      const fields = documentData.fields || {}
      const name = getFieldValue(fields.candidate_name)
      const email = getFieldValue(fields.email)

      setExtractedData({
        candidate_name: name,
        email: email,
        document_id: uploadResponse.document_id
      })
      setEditedName(name)
      setEditedEmail(email)

      setStep("confirm")
    } catch (error) {
      console.error("Upload/extraction failed:", error)
      toast.error(error instanceof Error ? error.message : "Failed to upload and extract CV")
    } finally {
      setUploading(false)
    }
  }

  const handleConfirmAndContinue = () => {
    // Update extracted data with edited values
    if (extractedData) {
      setExtractedData({
        ...extractedData,
        candidate_name: editedName,
        email: editedEmail
      })
    }
    setStep("course")
  }

  const handleFinalSubmit = async () => {
    if (!extractedData || !selectedCourse) return

    setStep("processing")

    try {
      // Use the screening endpoint with the already-extracted document
      const screeningResult = await apiClient.evaluateScreening(
        extractedData.document_id,
        selectedCourse.course_id
      )

      // Use the screening_id as the application_id
      toast.success("Application submitted successfully!")
      router.push(`/applications/${screeningResult.screening_id}`)
    } catch (error) {
      console.error("Screening failed:", error)
      toast.error(error instanceof Error ? error.message : "Failed to screen application")
      setStep("course")
    }
  }

  const handleReset = () => {
    setStep("upload")
    setFile(null)
    setExtractedData(null)
    setSelectedCourse(null)
    setEditedName("")
    setEditedEmail("")
    setEditingName(false)
    setEditingEmail(false)
    setUploading(false)
  }

  return (
    <div className="p-8 max-w-4xl mx-auto">
      {/* Header */}
      <div className="mb-8">
        <Link href="/applications" className="inline-flex items-center text-sm text-muted-foreground hover:text-foreground mb-4">
          <ArrowLeft className="w-4 h-4 mr-1" />
          Back to Applications
        </Link>
        <h1 className="text-3xl font-bold text-foreground mb-2">New Application</h1>
        <p className="text-muted-foreground">
          Upload a CV for screening against course eligibility criteria.
        </p>
      </div>

      {/* Progress Steps */}
      <div className="flex items-center gap-4 mb-8">
        <div className={`flex items-center gap-2 ${step === "upload" || step === "confirm" || step === "course" || step === "processing" ? "text-primary" : "text-muted-foreground"}`}>
          <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
            step === "upload" || step === "confirm" || step === "course" || step === "processing" ? "bg-primary text-primary-foreground" : "bg-muted"
          }`}>
            1
          </div>
          <span className="text-sm font-medium">Upload CV</span>
        </div>
        <div className="flex-1 h-px bg-border" />
        <div className={`flex items-center gap-2 ${step === "confirm" || step === "course" || step === "processing" ? "text-primary" : "text-muted-foreground"}`}>
          <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
            step === "confirm" || step === "course" || step === "processing" ? "bg-primary text-primary-foreground" : "bg-muted"
          }`}>
            2
          </div>
          <span className="text-sm font-medium">Confirm Details</span>
        </div>
        <div className="flex-1 h-px bg-border" />
        <div className={`flex items-center gap-2 ${step === "course" || step === "processing" ? "text-primary" : "text-muted-foreground"}`}>
          <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
            step === "course" || step === "processing" ? "bg-primary text-primary-foreground" : "bg-muted"
          }`}>
            3
          </div>
          <span className="text-sm font-medium">Select Course</span>
        </div>
      </div>

      {/* Step 1: Upload CV */}
      {step === "upload" && (
        <div className="space-y-6">
          <Card
            onDrop={handleDrop}
            onDragOver={(e) => e.preventDefault()}
            className="p-12 border-2 border-dashed border-border hover:border-primary transition-colors cursor-pointer"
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
                <p className="text-lg font-medium">Drag and drop your CV here</p>
                <p className="text-sm text-muted-foreground">or click to browse</p>
                <p className="text-xs text-muted-foreground">PDF files only, max 50MB</p>
              </div>
            )}
            <input
              id="cv-upload"
              type="file"
              accept=".pdf"
              onChange={handleFileSelect}
              className="hidden"
            />
          </Card>

          <div className="flex justify-end">
            <Button
              size="lg"
              disabled={!file || uploading}
              onClick={handleUploadAndExtract}
              className="bg-primary hover:bg-primary/90"
            >
              {uploading ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Extracting...
                </>
              ) : (
                <>
                  Upload & Extract
                  <FileText className="w-4 h-4 ml-2" />
                </>
              )}
            </Button>
          </div>
        </div>
      )}

      {/* Step 2: Confirm Extracted Details */}
      {step === "confirm" && extractedData && (
        <div className="space-y-6">
          <Card className="p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-xl font-bold text-foreground flex items-center gap-2">
                <CheckCircle className="w-6 h-6 text-green-500" />
                Confirm Extracted Information
              </h2>
              <p className="text-sm text-muted-foreground">
                We extracted the following from the CV. Edit if needed.
              </p>
            </div>

            <div className="space-y-4">
              {/* Candidate Name */}
              <div className="p-4 bg-muted/50 rounded-lg">
                <div className="flex items-center justify-between mb-2">
                  <Label className="flex items-center gap-2">
                    <User className="w-4 h-4" />
                    Candidate Name
                  </Label>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setEditingName(!editingName)}
                  >
                    <Edit className="w-4 h-4" />
                  </Button>
                </div>
                {editingName ? (
                  <div className="flex gap-2">
                    <Input
                      value={editedName}
                      onChange={(e) => setEditedName(e.target.value)}
                      className="flex-1"
                      placeholder="Enter candidate name"
                    />
                    <Button
                      size="sm"
                      onClick={() => {
                        setEditingName(false)
                        setExtractedData({ ...extractedData, candidate_name: editedName })
                      }}
                    >
                      Save
                    </Button>
                  </div>
                ) : (
                  <p className="text-foreground font-medium">
                    {extractedData.candidate_name || "Not found in CV"}
                  </p>
                )}
              </div>

              {/* Email */}
              <div className="p-4 bg-muted/50 rounded-lg">
                <div className="flex items-center justify-between mb-2">
                  <Label className="flex items-center gap-2">
                    <Mail className="w-4 h-4" />
                    Email Address
                  </Label>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setEditingEmail(!editingEmail)}
                  >
                    <Edit className="w-4 h-4" />
                  </Button>
                </div>
                {editingEmail ? (
                  <div className="flex gap-2">
                    <Input
                      type="email"
                      value={editedEmail}
                      onChange={(e) => setEditedEmail(e.target.value)}
                      className="flex-1"
                      placeholder="Enter email address"
                    />
                    <Button
                      size="sm"
                      onClick={() => {
                        setEditingEmail(false)
                        setExtractedData({ ...extractedData, email: editedEmail })
                      }}
                    >
                      Save
                    </Button>
                  </div>
                ) : (
                  <p className="text-foreground font-medium">
                    {extractedData.email || "Not found in CV"}
                  </p>
                )}
                <p className="text-xs text-muted-foreground mt-1">
                  Used for sending payment link upon approval
                </p>
              </div>
            </div>

            <div className="flex gap-3">
              <Button variant="outline" onClick={handleReset} className="flex-1">
                Start Over
              </Button>
              <Button
                size="lg"
                onClick={handleConfirmAndContinue}
                className="flex-1 bg-primary hover:bg-primary/90"
              >
                Confirm & Continue
                <GraduationCap className="w-4 h-4 ml-2" />
              </Button>
            </div>
          </Card>
        </div>
      )}

      {/* Step 3: Select Course */}
      {step === "course" && (
        <div className="space-y-6">
          <Card className="p-6">
            <h2 className="text-xl font-bold text-foreground mb-4 flex items-center gap-2">
              <GraduationCap className="w-6 h-6" />
              Select Course
            </h2>
            <p className="text-muted-foreground mb-6">
              Choose a course to evaluate the candidate's eligibility.
            </p>

            {coursesLoading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
              </div>
            ) : (
              <div className="grid gap-4">
                {courses?.map((course) => (
                  <Card
                    key={course.course_id}
                    className={`cursor-pointer transition-all ${
                      selectedCourse?.course_id === course.course_id
                        ? "ring-2 ring-primary bg-primary/5"
                        : "hover:bg-accent"
                    }`}
                    onClick={() => setSelectedCourse(course)}
                  >
                    <div className="p-4">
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
                    </div>
                  </Card>
                ))}
              </div>
            )}
          </Card>

          <div className="flex gap-3">
            <Button variant="outline" onClick={() => setStep("confirm")} className="flex-1">
              Back
            </Button>
            <Button
              size="lg"
              disabled={!selectedCourse}
              onClick={handleFinalSubmit}
              className="flex-1 bg-primary hover:bg-primary/90"
            >
              Submit Application
            </Button>
          </div>
        </div>
      )}

      {/* Step 4: Processing */}
      {step === "processing" && (
        <Card className="p-12 text-center">
          <div className="flex justify-center mb-6">
            <div className="p-4 bg-primary/10 rounded-lg">
              <Loader2 className="w-12 h-12 text-primary animate-spin" />
            </div>
          </div>
          <h2 className="text-2xl font-bold text-foreground mb-2">Screening Application</h2>
          <p className="text-muted-foreground mb-6">
            We're evaluating the CV against the course criteria. This may take a moment...
          </p>
          <div className="space-y-2 text-sm text-left max-w-md mx-auto">
            <div className="flex items-center gap-2">
              <CheckCircle className="w-4 h-4 text-green-500" />
              <span>CV uploaded and extracted</span>
            </div>
            <div className="flex items-center gap-2">
              <CheckCircle className="w-4 h-4 text-green-500" />
              <span>Candidate: {extractedData?.candidate_name}</span>
            </div>
            <div className="flex items-center gap-2">
              <Loader2 className="w-4 h-4 text-primary animate-spin" />
              <span>Screening against {selectedCourse?.name}...</span>
            </div>
            <div className="flex items-center gap-2 text-muted-foreground">
              <div className="w-4 h-4 rounded-full border-2 border-border" />
              <span>Generating recommendation...</span>
            </div>
          </div>
        </Card>
      )}
    </div>
  )
}
