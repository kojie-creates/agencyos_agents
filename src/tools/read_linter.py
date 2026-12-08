\"\"\"Automated File Reader & Linter Agent.\"\"\"

import os
from pathlib import Path
from typing import List, Dict

def read_directory(root_dir: str) -> Dict[str, List[str]]:
    """
    Traverses a directory and reads the content of all found text files.

    Args:
        root_dir: The root directory path to scan.

    Returns:
        A dictionary where keys are file paths and values are their contents.
    """
    print(f"--- Starting scan of directory: {root_dir} ---")
    readout: Dict[str, List[str]] = {}
    root_path = Path(root_dir)

    if not root_path.exists():
        print(f"[ERROR] Directory not found: {root_dir}")
        return readout

    for path in root_path.rglob('*'):
        path_str = str(path)
        # Skip directories, symbolic links that point to directories (to prevent recursion loops), and non-text files.
        if path.is_file() and not path.is_symlink():
            try:
                content = path.read_text(encoding='utf-8', errors='ignore')
                readout[path_str] = [f"--- START CONTENT ---\n{content}\n--- END CONTENT ---"]
                print(f"[SUCCESS] Read file: {Path(path_str).name}")
            except PermissionError:
                print(f"[SKIP] Permission denied for file: {path.name}")
            except Exception as e:
                # Catches binary files, encoding errors, etc.
                readout[path_str] = [f"--- ERROR READING FILE ({type(e).__name__}): {e} ---"]
                print(f"[FAIL] Could not read file {path.name}: {e}")

    return readout


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="File Reading Agent for AgencyOS.")
    parser.add_argument("root_directory", help="The root directory to scan.")
    args = parser.parse_args()

    # This simple print statement simulates the agent's output
    results = read_directory(args.root_directory)
    print("\n\n=== SCAN COMPLETE ===")
    print(f"Total files scanned and attempted: {len(results)}")
    # In a real application, you would now process or save 'results'
    # For this simulation, we just confirm the dictionary structure is populated.
    
