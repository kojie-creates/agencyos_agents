"""
WQ-UNI-230: Accessibility Statement Tests

Tests for the OBEXGATE accessibility statement published at
ui/dist/accessibility/index.html.

Requirements verified:
1. File exists at the specified location
2. Contains all required sections per architect design §3
3. Header includes human-readable date (Reviewed [Month Day, Year])
4. Target standard declared (WCAG 2.2 AA)
5. Known limitations are specific and actionable (Invariant 1 + 2)
6. Contact method is present with monitored inbox and response timeframe
7. Dating protocol is documented
8. Assessment methodology is documented
9. No forward-looking accessibility promises
"""

import os
import re
import unittest


ACCESSIBILITY_HTML = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "ui", "dist", "accessibility", "index.html"
)


class TestAccessibilityStatementExists(unittest.TestCase):
    """The static HTML file must exist at the correct path."""

    def test_file_exists(self):
        self.assertTrue(
            os.path.isfile(ACCESSIBILITY_HTML),
            f"Accessibility statement not found at {ACCESSIBILITY_HTML}"
        )

    def test_is_valid_html(self):
        with open(ACCESSIBILITY_HTML, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("<!DOCTYPE html>", content[:50])
        self.assertIn("</html>", content[-20:])


class TestAccessibilityStatementStructure(unittest.TestCase):
    """All required sections from architect design §3 must be present."""

    def setUp(self):
        with open(ACCESSIBILITY_HTML, "r", encoding="utf-8") as f:
            self.content = f.read()

    def test_header_title_present(self):
        self.assertIn("OBEXGATE Accessibility Statement", self.content)

    def test_date_header_present(self):
        # Must match format "Reviewed [Month Day, Year]" — not ISO8601 only
        self.assertTrue(
            re.search(r"Reviewed\s+[A-Z][a-z]+\s+\d{1,2},\s+\d{4}", self.content),
            "Date must be human-readable (e.g., 'Reviewed April 17, 2026')"
        )

    def test_target_standard_wcag_22_aa(self):
        self.assertIn("WCAG", self.content)
        self.assertIn("2.2", self.content)
        self.assertIn("AA", self.content)

    def test_target_standard_declaration_full(self):
        # Full declaration from spec §3.2
        self.assertIn("Web Content Accessibility Guidelines", self.content)

    def test_known_limitations_section_present(self):
        self.assertIn("Known Limitations", self.content)

    def test_contact_method_section_present(self):
        self.assertIn("Contact Method", self.content)

    def test_technical_dependencies_section_present(self):
        self.assertIn("Technical Dependencies", self.content)

    def test_dating_protocol_section_present(self):
        self.assertIn("Review and Dating Protocol", self.content)

    def test_assessment_methodology_present(self):
        self.assertIn("Assessment Methodology", self.content)


class TestKnownLimitationsSpecificity(unittest.TestCase):
    """Known limitations must be specific (Invariant 1) and explicitly state when
    no workaround is available (Invariant 2). Generic disclaimers are not permitted."""

    def setUp(self):
        with open(ACCESSIBILITY_HTML, "r", encoding="utf-8") as f:
            self.content = f.read().lower()

    def test_no_generic_disclaimer(self):
        # The phrase "some features may not be fully accessible" is forbidden
        self.assertNotIn(
            "some features may not be fully accessible",
            self.content,
            "Generic disclaimers are not permitted per Invariant 1"
        )

    def test_each_limitation_has_what_why_workaround(self):
        # Each limitation must have What / Why / Workaround structure
        # HTML implementation uses <strong> for bold
        self.assertIn("<strong>what:</strong>", self.content)
        self.assertIn("<strong>why:</strong>", self.content)
        self.assertIn("<strong>workaround:</strong>", self.content)

    def test_limitation_1_primary_button_light(self):
        self.assertIn("primary button text contrast (light mode)", self.content)

    def test_limitation_2_primary_button_dark(self):
        self.assertIn("primary button text contrast (dark mode)", self.content)

    def test_limitation_3_muted_text_nearwhite(self):
        self.assertIn("muted text on near-white", self.content)

    def test_limitation_4_error_destructive_surface(self):
        self.assertIn("error and destructive message text", self.content)

    def test_no_workaround_is_explicitly_stated(self):
        # At least one limitation must say "no workaround available"
        self.assertIn(
            "no workaround available",
            self.content,
            "Invariant 2: No Silent Defaults — explicitly state when no workaround"
        )


class TestContactMethod(unittest.TestCase):
    """Contact method must include mechanism, timeframe, and named role."""

    def setUp(self):
        with open(ACCESSIBILITY_HTML, "r", encoding="utf-8") as f:
            self.content = f.read()

    def test_email_address_present(self):
        # Must have an email address for accessibility feedback
        self.assertTrue(
            re.search(r"accessibility@[\w.-]+", self.content),
            "Contact email must be present"
        )

    def test_response_timeframe_5_business_days(self):
        self.assertIn("5 business days", self.content)

    def test_monitored_by_named_role(self):
        # Must name the role or team that monitors this inbox
        self.assertTrue(
            re.search(r"(product steward|monitored by)", self.content, re.IGNORECASE),
            "Contact method must name the role that monitors the inbox"
        )


class TestDatingProtocol(unittest.TestCase):
    """Dating protocol must be documented with all four requirements from spec §5."""

    def setUp(self):
        with open(ACCESSIBILITY_HTML, "r", encoding="utf-8") as f:
            self.content = f.read().lower()

    def test_initial_publication_requirement(self):
        self.assertIn("initial publication", self.content)

    def test_scheduled_review_requirement(self):
        self.assertIn("scheduled review", self.content)

    def test_reactive_update_requirement(self):
        self.assertIn("reactive update", self.content)

    def test_audit_trail_git_history(self):
        self.assertIn("git history", self.content)


class TestNoForwardLookingPromises(unittest.TestCase):
    """The statement must not make forward-looking accessibility promises."""

    def setUp(self):
        with open(ACCESSIBILITY_HTML, "r", encoding="utf-8") as f:
            self.content = f.read().lower()

    def test_no_future_perfect_tense_promises(self):
        # Scan for "will", "will be", "will meet" which indicate future promises
        # Allow "will acknowledge" (contact response, not accessibility level)
        future_promise = re.findall(
            r"\bwill\s+(be|become|meet|achieve|conform|comply|ensure)\b",
            self.content
        )
        self.assertEqual(
            [],
            future_promise,
            f"Forward-looking promises found: {future_promise}. "
            "The statement must not promise future accessibility levels."
        )


class TestContrastAuditCrossReference(unittest.TestCase):
    """Must reference the WQ-UNI-233 contrast audit report."""

    def setUp(self):
        with open(ACCESSIBILITY_HTML, "r", encoding="utf-8") as f:
            self.content = f.read()

    def test_contrast_audit_report_referenced(self):
        self.assertIn("contrast_audit_report.md", self.content)


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import unittest
    print(f"\nAccessibility statement path: {ACCESSIBILITY_HTML}")
    print(f"File exists: {os.path.isfile(ACCESSIBILITY_HTML)}")
    if os.path.isfile(ACCESSIBILITY_HTML):
        with open(ACCESSIBILITY_HTML, "r", encoding="utf-8") as f:
            size = len(f.read())
        print(f"File size: {size} bytes")
    print()
    unittest.main(verbosity=2)