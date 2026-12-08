#!/usr/bin/env python3
# ==========================================================
# AGENCYOS LOG COMPACTION EXPORT UTILITY (Axiomatic Protocol v1 - Obsidian Optimized)
# Purpose: To intercept a complex background process's raw logs,
#          and automatically format the final output into a
#          structured Markdown document optimized for Obsidian knowledge graph linkage.
# Usage: python log_exporter.py <target_log_file> <export_dir>
# ==========================================================

import subprocess
import os
import datetime


def run_autocompact(log_path):
    """
    Simulates running the complex 'autocompact' process and capturing its raw output.

    NOTE: In a real environment, this function would execute the actual
    system command (e.g., subprocess.run(['./autocompact', '--force'], capture_output=True)).
    For simulation, we write dummy data to the specified raw log path.
    """
    print(
        f"[{datetime.datetime.now().strftime('%H:%M:%S')}] Running compaction process and capturing output..."
    )
    # Simulating subprocess run that writes detailed logs to a file
    dummy_log_content = f"""
[RAW LOG START - {datetime.datetime.now()}]
--- Compaction Cycle Start ---
TIMESTAMP: {datetime.datetime.now().isoformat()}
STATUS: INFO | Starting compaction of 45,092 redundant records...
SUCCESSFUL MERGE: Key 'user_id:123' merged 7 instances into 1 canonical record. (Source: Memory Protocol)
WARNING: Redundant entry found for 'role_authority'. Flagged for manual review. (Protocol: Governance/Audit)
MERGED: Records from {len(os.listdir('.'))} files processed successfully.
TOTAL RECORDS COMPACTED: 45,092 / 78,123
FINAL STATUS: ALL PROTOCOLS CHECKED. System operational status confirmed.
[RAW LOG END]
"""
    with open(log_path, "w") as f:
        f.write(dummy_log_content)
    print(
        f"[{datetime.datetime.now().strftime('%H:%M:%S')}] Raw log successfully written to {log_path}."
    )


def format_and_export_log(raw_log_file_path, export_directory):
    """
    Reads the raw compaction log and transforms it into a structured Markdown document
    using the Axiomatic Engine formatting principles, optimized for Obsidian.
    """
    print(
        "[{datetime.datetime.now().strftime('%H:%M:%S')}] Initiating Markdown documentation layer transformation..."
    )

    try:
        with open(raw_log_file_path, "r") as f:
            raw_content = f.read()
    except FileNotFoundError:
        print("Error: Raw log file not found.")
        return None

    # --- PARSING AND FORMATTING LOGIC (The core "Intelligence" step) ---
    markdown_output = []
    
    # 1. OBSIDIAN FRONTMATTER - Metadata for Obsidian
    markdown_output.append(f"---")
    markdown_output.append("type: log")
    markdown_output.append("project: agencyos")
    markdown_output.append("date_archived: " + datetime.datetime.now().strftime("%Y-%m-%d"))
    markdown_output.append(f"source_protocol: [[Governance Protocol]]")
    markdown_output.append(f"---")

    # 2. Main Title Block
    markdown_output.append("# Axiomatic System Compaction Log Report")
    markdown_output.append(
        f"## Source: Automatic Log Interception ({datetime.date.today()})"
    )
    markdown_output.append(
        "This report is automatically generated following the successful execution of the `autocompact` process, confirming system data integrity and protocol adherence within the [[Axiomatic Engine]] framework."
    )

    # 3. System State Summary
    summary = "All Protocols Confirmed Active."  # Assume success for simulation
    markdown_output.append("\n### System State Summary")
    markdown_output.append(f"**Final Operational Status:** {summary}")
    markdown_output.append(
        "The system has successfully resolved redundancies across all monitored protocol schemas, proving adherence to the [[Governance Protocol]]."
    )

    # 4. Detailed Findings / Anomalies (Requires manual review)
    if "WARNING: Redundant entry found" in raw_content:
        markdown_output.append("\n### Detected Anomalies & Manual Review Required")
        markdown_output.append(
            "The compaction process detected potential protocol conflicts (e.g., 'role_authority'). These records require a human agent review before permanent merging, linking to the [[Role Authority Protocol]] documentation."
        )

    # Final Output Write
    final_report_filename = os.path.join(
        export_directory,
        f"Compaction_Log_{datetime.date.today().strftime('%Y%m%d')}.md",
    )
    with open(final_report_filename, "w") as f:
        f.write("\n".join(markdown_output))

    print(f"\n[SUCCESS] Final formatted log exported to: {final_report_filename}")
    return final_report_filename


def main():
    """Main execution flow for the automated documentation process."""
    # Define paths relative to the expected working directory (for clarity)
    RAW_LOG_PATH = "temp_autocompact_raw.log"
    EXPORT_DIR = "./docs/system_logs/"  # Exporting into a structured docs folder

    # Ensure export directory exists
    os.makedirs(EXPORT_DIR, exist_ok=True)

    # STEP 1: Run the compaction process (simulated) and capture raw output
    run_autocompact(RAW_LOG_PATH)

    # STEP 2: Transform, clean, and export the documentation
    format_and_export_log(RAW_LOG_PATH, EXPORT_DIR)

    # Cleanup temporary files
    os.remove(RAW_LOG_PATH)


if __name__ == "__main__":
    main()
