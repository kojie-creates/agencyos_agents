"""Pattern Validation Service."""

import yaml
from pathlib import Path
from typing import Dict, Any, List

class PatternValidator:
    """
    Validates patterns loaded from src/patterns/*.yml against defined logical constraints.
    This service detects structural flaws (like circular dependencies) and semantic 
    violations that the human-readable YAML cannot prevent.
    """

    def __init__(self, pattern_dir: str = "src/patterns"):
        self.pattern_dir = Path(pattern_dir)
        self.loaded_patterns: Dict[str, Any] = {}
        print(f"Validator initialized for patterns in: {self.pattern_dir}")

    def load_all(self) -> None:
        """Loads and parses all YAML files found in the pattern directory."""
        if not self.pattern_dir.exists():
            raise FileNotFoundError(f"Pattern directory not found at {self.pattern_dir}")

        for file_path in self.pattern_dir.glob('*.yml'):
            try:
                with open(file_path, 'r') as f:
                    data = yaml.safe_load(f)
                
                # Use filename (without extension) as the key for easy reference
                key = file_path.stem 
                self.loaded_patterns[key] = data
                print(f"[LOADED] Successfully loaded pattern: {key}")

            except yaml.YAMLError as e:
                raise ValueError(f"YAML parsing failed in {file_path.name}: {e}")
            except Exception as e:
                print(f"[WARN] Could not load {file_path.name}. Skipping. Error: {e}")

    def validate(self) -> tuple[bool, List[str]]:
        """Runs all structural and semantic checks on the loaded patterns."""
        all_errors: List[str] = []
        is_valid = True
        print("\n--- Running Structural Checks ---")
        
        # 1. Check for Circular Dependencies (Graph Cycle Detection)
        has_cycle, cycle_path = self._detect_cycles()
        if has_cycle:
            all_errors.append(f"CRITICAL ERROR: Circular dependency detected in patterns: {', '.join(cycle_path)}")
            is_valid = False

        # 2. Run Semantic and Constraint Checks (ADR-driven validation)
        print("\n--- Running Semantic Checks ---")
        for name, pattern in self.loaded_patterns.items():
            semantic_errors = self._validate_pattern_semantics(name, pattern)
            if semantic_errors:
                all_errors.extend(semantic_errors)
                is_valid = False
        
        return is_valid, all_errors


    # --- Internal Validation Methods ---

    def _detect_cycles(self) -> tuple[bool, List[str]]:
        """Real DFS cycle detection over the pattern dependency graph."""
        print("[CHECK] Running Graph Cycle Detection...")
        # Build adjacency from depends_on entries across all loaded patterns
        graph: Dict[str, List[str]] = {}
        for name, pattern in self.loaded_patterns.items():
            services = pattern.get("services", {})
            for svc_name, svc in services.items():
                deps = list((svc.get("depends_on", {}) or {}).keys())
                graph.setdefault(svc_name, []).extend(deps)

        visited: Dict[str, int] = {}  # 0=unvisited, 1=in current path, 2=done
        cycle_path: List[str] = []

        def dfs(node: str, path: List[str]) -> bool:
            visited[node] = 1
            path.append(node)
            for edge in graph.get(node, []):
                state = visited.get(edge, 0)
                if state == 1:  # back edge -> cycle
                    cycle_path.extend(path + [edge])
                    return True
                if state == 0 and dfs(edge, path):
                    return True
            visited[node] = 2
            path.pop()
            return False

        has_cycle = False
        for node in graph:
            if visited.get(node, 0) == 0:
                has_cycle = dfs(node, [])
        if has_cycle:
            return True, cycle_path
        return False, []

    def _validate_pattern_semantics(self, name: str, pattern: Dict[str, Any]) -> List[str]:
        """Checks the pattern content against defined business rules (e.g., size checks)."""
        errors: List[str] = []
        print(f"  [VALIDATING] {name}...")

        # --- Example Semantic Rule 1: Governance Pattern Minimum Size ---
        if name == "governance" and len(pattern.get("members", [])) < 3:
            errors.append("SEMANTIC FAIL: The 'governance' pattern must define at least three required roles.")

        # --- Example Semantic Rule 2: Unique Identifier Check (e.g., preventing overlap) ---
        if name == "department" and any(member['role'] == 'head' for member in pattern.get('members', [])):
            # This logic would need to check against a central repository of defined roles.
            pass 

        return errors


def main():
    """CLI entrypoint for the Pattern Validator."""
    print("=========================================")
    print("  AGENCYOS PATTERN VALIDATION ENGINE V1.0")
    print("=========================================")

    validator = PatternValidator()
    try:
        # Step 1: Load all patterns to memory
        validator.load_all()
    except (FileNotFoundError, ValueError) as e:
        print(f"\n[FATAL] Initialization failed: {e}")
        return 1

    # Step 2: Run validation checks
    is_valid, errors = validator.validate()

    if is_valid:
        print("\n=========================================")
        print("✅ SUCCESS: All patterns passed structural and semantic validation!")
        print("=========================================")
        return 0
    else:
        print("\n=========================================")
        print("❌ FAILURE: One or more pattern violations detected! Review the errors above.")
        print(f"Total Errors Found: {len(errors)}")
        for err in errors:
            print(f"  -> {err}")
        print("=========================================")
        return 1


if __name__ == "__main__":
    import sys
    sys.exit(main())