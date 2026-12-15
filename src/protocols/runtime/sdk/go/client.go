// runtime/sdk/go/client.go -- WQ-UNI-221
//
// OBEXGATE Go SDK interface stubs.
//
// NOTE: This is an interface stub. Full implementation is deferred until a
// Go test runner is configured for this repository. All types below match the
// WQ-UNI-220 API contract exactly.
//
// Package: obexgate
// Wraps:
//   POST   /v1/auth/token
//   POST   /v1/submissions
//   GET    /v1/submissions/{id}/status
//   GET    /v1/submissions/{id}/violations
//   GET    /v1/artifacts/export
//   GET    /v1/audit-log

package obexgate

import (
	"context"
	"errors"
)

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------

// ClientConfig holds configuration for OBEXGATEClient.
type ClientConfig struct {
	// BaseURL is the API base URL (e.g. "https://api.obexgate.example.com").
	BaseURL string

	// APIKey is the tenant API key (sk_live_* or sk_test_*).
	// Mutually exclusive with BearerToken.
	APIKey string

	// BearerToken is the JWT Bearer token.
	// Mutually exclusive with APIKey.
	BearerToken string

	// MaxRetries is the maximum number of retry attempts on transient failures.
	// Default: 3.
	MaxRetries int

	// BaseDelayMs is the initial backoff delay in milliseconds.
	// Default: 500.
	BaseDelayMs int

	// TimeoutMs is the per-request timeout in milliseconds.
	// Default: 30000.
	TimeoutMs int

	// APIVersion is the URL version prefix. Default: "v1".
	APIVersion string
}

// ---------------------------------------------------------------------------
// Auth models
// ---------------------------------------------------------------------------

// TokenRequest is the body for POST /v1/auth/token.
type TokenRequest struct {
	Email      string `json:"email"`
	Credential string `json:"credential"`
}

// TokenResponse is the response from POST /v1/auth/token.
type TokenResponse struct {
	Token     string `json:"token"`
	ExpiresAt string `json:"expires_at"` // ISO8601 UTC
}

// ---------------------------------------------------------------------------
// Submission models
// ---------------------------------------------------------------------------

// SubmissionRequest is the body for POST /v1/submissions.
type SubmissionRequest struct {
	SystemID      string                 `json:"system_id"`
	SchemaID      string                 `json:"schema_id"`
	FieldValues   map[string]interface{} `json:"field_values"`
	EvidenceRefs  map[string]interface{} `json:"evidence_refs,omitempty"`
	TraceID       string                 `json:"trace_id,omitempty"`
	SubmitterID   string                 `json:"submitter_id,omitempty"`
	SubmitterRole string                 `json:"submitter_role,omitempty"`
}

// SubmissionResponse is the response from POST /v1/submissions.
type SubmissionResponse struct {
	SubmissionID        string `json:"submission_id"`
	TraceID             string `json:"trace_id"`
	Status              string `json:"status"`
	EnforcementDecision string `json:"enforcement_decision,omitempty"`
	SubmittedAt         string `json:"submitted_at"`
}

// ---------------------------------------------------------------------------
// Status models
// ---------------------------------------------------------------------------

// ViolationsSummary is the embedded violation count summary.
type ViolationsSummary struct {
	UCLViolationCount             int `json:"ucl_violation_count"`
	SODViolationCount             int `json:"sod_violation_count"`
	Art14OversightViolationCount  int `json:"art14_oversight_violation_count"`
}

// StatusResponse is the response from GET /v1/submissions/{id}/status.
type StatusResponse struct {
	SubmissionID        string             `json:"submission_id"`
	TraceID             string             `json:"trace_id"`
	Status              string             `json:"status"`
	EnforcementDecision string             `json:"enforcement_decision,omitempty"`
	DecisionHash        string             `json:"decision_hash,omitempty"`
	DecidedAt           string             `json:"decided_at,omitempty"`
	ViolationsSummary   *ViolationsSummary `json:"violations_summary,omitempty"`
}

// ---------------------------------------------------------------------------
// Violations models
// ---------------------------------------------------------------------------

// ViolationRecord is a single violation entry.
type ViolationRecord struct {
	ViolationID      string   `json:"violation_id"`
	ViolationType    string   `json:"violation_type"`
	ControlID        string   `json:"control_id"`
	Severity         string   `json:"severity"`
	Description      string   `json:"description"`
	BindingInvariant string   `json:"binding_invariant"`
	DetectedAt       string   `json:"detected_at"`
	EvidenceRefs     []string `json:"evidence_refs"`
}

// ViolationsResponse is the response from GET /v1/submissions/{id}/violations.
type ViolationsResponse struct {
	SubmissionID string            `json:"submission_id"`
	Violations   []ViolationRecord `json:"violations"`
	TotalCount   int               `json:"total_count"`
}

// ViolationsOptions holds optional filters for GetViolations.
type ViolationsOptions struct {
	Type     string // "ucl" | "sod" | "art14" | "all"
	Severity string // "critical" | "major" | "minor" | "all"
}

// ---------------------------------------------------------------------------
// Artifact models
// ---------------------------------------------------------------------------

// ArtifactResponse is the response from GET /v1/artifacts/export.
type ArtifactResponse struct {
	ArtifactID   string      `json:"artifact_id"`
	ArtifactType string      `json:"artifact_type"`
	Format       string      `json:"format"`
	GeneratedAt  string      `json:"generated_at"`
	Content      interface{} `json:"content"` // base64-encoded PDF or JSON object
}

// ExportOptions holds optional parameters for ExportArtifact.
type ExportOptions struct {
	SubmissionID string
	Format       string // "json" | "pdf"
}

// ---------------------------------------------------------------------------
// Audit log models
// ---------------------------------------------------------------------------

// AuditLogResponse is the response from GET /v1/audit-log.
type AuditLogResponse struct {
	Events     []map[string]interface{} `json:"events"`
	TotalCount int                      `json:"total_count"`
	HasMore    bool                     `json:"has_more"`
}

// AuditLogOptions holds optional filters for GetAuditLog.
type AuditLogOptions struct {
	TraceID   string
	StartDate string // ISO8601 UTC
	EndDate   string // ISO8601 UTC
	EventType string
}

// ---------------------------------------------------------------------------
// Error types
// ---------------------------------------------------------------------------

// OBEXGATEError is the base error type for all SDK errors.
type OBEXGATEError struct {
	Code       string
	Message    string
	Retryable  bool
	StatusCode int
}

func (e *OBEXGATEError) Error() string { return e.Message }

// ErrNotImplemented is returned by stub methods.
var ErrNotImplemented = errors.New("not implemented: full Go SDK pending test runner configuration")

// ---------------------------------------------------------------------------
// Client stub
// ---------------------------------------------------------------------------

// OBEXGATEClient is the OBEXGATE Go SDK client.
//
// STUB: All methods return ErrNotImplemented. This file defines the typed
// interface contract only. Full implementation requires a configured Go
// test environment.
type OBEXGATEClient struct {
	config ClientConfig
}

// NewOBEXGATEClient constructs a new OBEXGATEClient.
func NewOBEXGATEClient(config ClientConfig) *OBEXGATEClient {
	return &OBEXGATEClient{config: config}
}

// GetToken exchanges email + credential for a JWT bearer token.
// POST /v1/auth/token
func (c *OBEXGATEClient) GetToken(ctx context.Context, req TokenRequest) (*TokenResponse, error) {
	return nil, ErrNotImplemented
}

// Submit submits a candidate for governance admission evaluation.
// POST /v1/submissions
func (c *OBEXGATEClient) Submit(ctx context.Context, req SubmissionRequest) (*SubmissionResponse, error) {
	return nil, ErrNotImplemented
}

// GetStatus queries the enforcement status of a submission.
// GET /v1/submissions/{submissionID}/status
func (c *OBEXGATEClient) GetStatus(ctx context.Context, submissionID string) (*StatusResponse, error) {
	return nil, ErrNotImplemented
}

// GetViolations retrieves violations for a submission. Requires auditor role.
// GET /v1/submissions/{submissionID}/violations
func (c *OBEXGATEClient) GetViolations(ctx context.Context, submissionID string, opts *ViolationsOptions) (*ViolationsResponse, error) {
	return nil, ErrNotImplemented
}

// ExportArtifact exports a compliance artifact. Requires auditor role.
// GET /v1/artifacts/export
func (c *OBEXGATEClient) ExportArtifact(ctx context.Context, artifactType string, opts *ExportOptions) (*ArtifactResponse, error) {
	return nil, ErrNotImplemented
}

// GetAuditLog queries the immutable audit log. Requires auditor role.
// GET /v1/audit-log
func (c *OBEXGATEClient) GetAuditLog(ctx context.Context, opts *AuditLogOptions) (*AuditLogResponse, error) {
	return nil, ErrNotImplemented
}
