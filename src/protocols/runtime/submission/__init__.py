"""
runtime/submission — WQ-326.

Certification & Regulator Submission Package.

Composes a single, verifiable, read-only submission package over upstream
audit, regulator_proof, compliance, certification, rule version, and report
registry artifacts.  The composition layer never mutates upstream stores or
files outside its own bundle directory.
"""
from src.protocols.runtime.submission.schema import (
    CertificationSubmissionPackage,
    SectionRecord,
    SectionVerification,
    VerificationResult,
)
from src.protocols.runtime.submission.exporter import export_certification_package
from src.protocols.runtime.submission.verifier import verify_certification_package

__all__ = [
    "export_certification_package",
    "verify_certification_package",
    "CertificationSubmissionPackage",
    "SectionRecord",
    "SectionVerification",
    "VerificationResult",
]
