/**
 * runtime/sdk/typescript/index.ts -- WQ-UNI-221
 *
 * OBEXGATE TypeScript/Node SDK interface stubs.
 *
 * NOTE: This is an interface stub. Full implementation is deferred until
 * a JS/TS test runner (Jest, Vitest, or equivalent) is configured for this
 * repository. All types and interfaces below match the WQ-UNI-220 API contract.
 *
 * Wraps:
 *   POST   /v1/auth/token
 *   POST   /v1/submissions
 *   GET    /v1/submissions/{id}/status
 *   GET    /v1/submissions/{id}/violations
 *   GET    /v1/artifacts/export
 *   GET    /v1/audit-log
 */

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------

export interface OBEXGATEClientConfig {
  baseUrl: string;
  /** API key (sk_live_* or sk_test_*). Mutually exclusive with bearerToken. */
  apiKey?: string;
  /** JWT Bearer token. Mutually exclusive with apiKey. */
  bearerToken?: string;
  /** Maximum retry attempts on transient failures. Default: 3 */
  maxRetries?: number;
  /** Base backoff delay in milliseconds. Default: 500 */
  baseDelayMs?: number;
  /** Per-request timeout in milliseconds. Default: 30000 */
  timeoutMs?: number;
  /** API version prefix. Default: "v1" */
  apiVersion?: string;
}

// ---------------------------------------------------------------------------
// Auth models
// ---------------------------------------------------------------------------

export interface TokenRequest {
  email: string;
  credential: string;
}

export interface TokenResponse {
  token: string;
  expiresAt: string; // ISO8601 UTC
}

// ---------------------------------------------------------------------------
// Submission models
// ---------------------------------------------------------------------------

export interface SubmissionRequest {
  systemId: string;
  schemaId: string;
  fieldValues: Record<string, unknown>;
  evidenceRefs?: Record<string, unknown>;
  traceId?: string;
  submitterId?: string;
  submitterRole?: string;
}

export interface SubmissionResponse {
  submissionId: string;
  traceId: string;
  status: "SUBMITTED" | "EVALUATING" | "COMPLETED";
  enforcementDecision?: "PASS" | "FAIL" | "HOLD" | "SHADOW_PASS";
  submittedAt: string; // ISO8601 UTC
}

// ---------------------------------------------------------------------------
// Status models
// ---------------------------------------------------------------------------

export interface ViolationsSummary {
  uclViolationCount: number;
  sodViolationCount: number;
  art14OversightViolationCount: number;
}

export interface StatusResponse {
  submissionId: string;
  traceId: string;
  status: "SUBMITTED" | "EVALUATING" | "COMPLETED" | "HOLD";
  enforcementDecision?: "PASS" | "FAIL" | "HOLD" | "SHADOW_PASS";
  decisionHash?: string;
  decidedAt?: string; // ISO8601 UTC
  violationsSummary?: ViolationsSummary;
}

// ---------------------------------------------------------------------------
// Violations models
// ---------------------------------------------------------------------------

export interface ViolationRecord {
  violationId: string;
  violationType: "ucl_control_violation" | "sod_violation" | "art14_oversight_violation";
  controlId: string;
  severity: "critical" | "major" | "minor";
  description: string;
  bindingInvariant: string;
  detectedAt: string; // ISO8601 UTC
  evidenceRefs: string[];
}

export interface ViolationsResponse {
  submissionId: string;
  violations: ViolationRecord[];
  totalCount: number;
}

// ---------------------------------------------------------------------------
// Artifact models
// ---------------------------------------------------------------------------

export interface ArtifactResponse {
  artifactId: string;
  artifactType: "audit_trail" | "evidence_package" | "compliance_report";
  format: "json" | "pdf";
  generatedAt: string; // ISO8601 UTC
  content: unknown; // base64-encoded PDF string or JSON object
}

// ---------------------------------------------------------------------------
// Audit log models
// ---------------------------------------------------------------------------

export interface AuditLogResponse {
  events: Record<string, unknown>[];
  totalCount: number;
  hasMore: boolean;
}

// ---------------------------------------------------------------------------
// Error types
// ---------------------------------------------------------------------------

export class OBEXGATEError extends Error {
  constructor(
    public readonly code: string,
    public readonly message: string,
    public readonly retryable: boolean,
    public readonly statusCode?: number,
    public readonly raw?: Record<string, unknown>
  ) {
    super(message);
    this.name = "OBEXGATEError";
  }
}

export class AuthenticationError extends OBEXGATEError {}
export class AuthorizationError extends OBEXGATEError {}
export class NotFoundError extends OBEXGATEError {}
export class ValidationError extends OBEXGATEError {}
export class RateLimitError extends OBEXGATEError {}
export class TransportError extends OBEXGATEError {}
export class RetryExhaustedError extends OBEXGATEError {}
export class ServerError extends OBEXGATEError {}

// ---------------------------------------------------------------------------
// Client stub
// ---------------------------------------------------------------------------

/**
 * OBEXGATE TypeScript SDK client.
 *
 * STUB: Methods are not implemented. This file defines the typed interface
 * contract only. Full implementation requires a JS fetch/axios layer and
 * a configured test runner.
 */
export class OBEXGATEClient {
  constructor(private readonly config: OBEXGATEClientConfig) {}

  /** POST /v1/auth/token */
  async getToken(_request: TokenRequest): Promise<TokenResponse> {
    throw new Error("Not implemented: OBEXGATEClient.getToken");
  }

  /** POST /v1/submissions */
  async submit(_request: SubmissionRequest): Promise<SubmissionResponse> {
    throw new Error("Not implemented: OBEXGATEClient.submit");
  }

  /** GET /v1/submissions/{submissionId}/status */
  async getStatus(_submissionId: string): Promise<StatusResponse> {
    throw new Error("Not implemented: OBEXGATEClient.getStatus");
  }

  /** GET /v1/submissions/{submissionId}/violations */
  async getViolations(
    _submissionId: string,
    _options?: { type?: string; severity?: string }
  ): Promise<ViolationsResponse> {
    throw new Error("Not implemented: OBEXGATEClient.getViolations");
  }

  /** GET /v1/artifacts/export */
  async exportArtifact(
    _artifactType: "audit_trail" | "evidence_package" | "compliance_report",
    _options?: { submissionId?: string; format?: "json" | "pdf" }
  ): Promise<ArtifactResponse> {
    throw new Error("Not implemented: OBEXGATEClient.exportArtifact");
  }

  /** GET /v1/audit-log */
  async getAuditLog(_options?: {
    traceId?: string;
    startDate?: string;
    endDate?: string;
    eventType?: string;
  }): Promise<AuditLogResponse> {
    throw new Error("Not implemented: OBEXGATEClient.getAuditLog");
  }
}
