#!/usr/bin/env python3
# ==========================================================
# AGENCYOS SYSTEM DEMO ORCHESTRATOR (The Grand Proof-of-Concept)
# Purpose: To demonstrate the end-to-end operational flow of the
#          Axiomatic Engine by simulating a complex, successful transaction.
# Dependency: Requires 'scripts/system_log_exporter.py' to be executable.
# ==========================================================

import subprocess
import datetime
import os


def simulate_protocol_gate(input_context: str) -> bool:
    """
    Simulates the Protocol Gate Widget (Axiomatic Gate) check.
    This function embodies Phase III's findings and must pass for any operation to proceed.

    Returns True if all protocols pass, False otherwise.
    """
    print("\n" + "=" * 80)
    print("INITIATING PROTOCOL GATE SCAN: CHECKING FOR AXIOMATIC VALIDITY...")
    print(f"   [SOURCE CONTEXT]: {input_context}")

    # Simulate checks against 3 major protocols
    protocols = [
        {
            "name": "Governance Protocol",
            "status": True,
            "msg": "Compliance standards met.",
        },
        {
            "name": "Identity Protocol",
            "status": True,
            "msg": "Schema integrity verified.",
        },
        {
            "name": "Boundary Reentry Protocol",
            "status": True,
            "msg": "Context boundaries maintained.",
        },
    ]

    all_passed = True
    for p in protocols:
        if not p["status"]:
            print(f"[FAILURE] {p['name']}: {p['msg']}")
            all_passed = False
        else:
            # VISUALIZATION: Success Glow
            print(f"[SUCCESS] {p['name']} Protocol: {p['msg']} (ACTIVE)")

    if all_passed:
        return True
    else:
        return False


def run_system_demo():
    """Main function to orchestrate the entire system flow."""
    print("==============================================================")
    print("AGENCYOS SYSTEM DEMO START (The Axiomatic Engine Demo)")
    print(f"Date/Time Stamp: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("==============================================================\n")

    # --- STEP 1: INPUT & PROTOCOL GATE CHECK (Phase I/III Test) ---
    input_context = (
        "Simulation of @atlas discovery finding a high-value, unverified data stream."
    )
    if not simulate_protocol_gate(input_context):
        print("\nSYSTEM HALT: Protocol Gate Failure. Cannot proceed with the task.")
        return

    # --- STEP 2: CORE TASK EXECUTION (Phase II Test) ---
    task = "Process the discovered data stream using @bob's Engineering Coordinator expertise."
    print("\n" + "=" * 80)
    print(f"TASK INITIATED: {task}")
    print("   [SYSTEM LOG]: Executing Build Layer Guardian Protocol...")
    print(
        "   [STATUS]: System resources allocated. Data stream mapped onto internal schemas."
    )

    # Simulate the successful completion of the task
    print(
        "\n TASK COMPLETE: All engineering protocols passed. Data is now stable and ready for logging."
    )

    # --- STEP 3: DOCUMENTATION & EXPORT (The Closure) ---
    print("\n" + "=" * 80)
    print("AUTOMATIC LOG CAPTURE AND REPORTING TRIGGERED...")

    try:
        # Execute the log exporter utility we created.
        # We run it with a specific temporary file name for simulation purposes.
        subprocess.run(["python3", "scripts/system_log_exporter.py"], check=True)
        print("\n SYSTEM LOG EXPORT SUCCESSFUL!")
    except subprocess.CalledProcessError as e:
        print(
            f"\n CRITICAL ERROR: Failed to execute log exporter script. Error Code: {e.returncode}"
        )

    print("\n==============================================================")
    print(" DEMO COMPLETE. SYSTEM STATUS: COHERENT AND OPERATIONAL.")
    print("==============================================================")


if __name__ == "__main__":
    run_system_demo()
