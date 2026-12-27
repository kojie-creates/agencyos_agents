import subprocess
import json
import os
from datetime import datetime

# Configuration - Update these if your ports/paths differ
BASE_URL = "http://localhost:8090"
HEALTH_URL = f"{BASE_URL}/health"
REG_URL = f"{BASE_URL}/auth/register"
ME_URL = f"{BASE_URL}/auth/me"
TOPOLOGY_URL = f"{BASE_URL}/#/topology"

# Test Data
TEST_USER = {
    "email": "qa.test.user@example.com",
    "password": "SecurePass123!",
    "name": "QA Test User",
    "scope": "agent_runner"
}

class ValidationSuite:
    def __init__(self):
        self.results = []
        self.start_time = datetime.now()

    def run_command(self, cmd):
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            return result.returncode, result.stdout, result.stderr
        except Exception as e:
            return -1, "", str(e)

    def log_result(self, name, priority, success, note=""):
        self.results.append({
            "test_case": name,
            "priority": priority,
            "success": success,
            "note": note,
            "timestamp": datetime.now().isoformat()
        })

    def check_infrastructure(self):
        print("--- Checking Infrastructure (P0) ---")
        # Docker Health
        rc, stdout, stderr = self.run_command("docker compose ps | grep healthy")
        success = (rc == 0 and "healthy" in stdout)
        self.log_result("Docker Service Health", "P0", success, stdout.strip() if success else stderr)
        
        if not success:
            print("CRITICAL: Docker containers are not healthy. Skipping further checks.")
            return False

        # API Health
        rc, stdout, stderr = self.run_command(f"curl -s {HEALTH_URL}")
        success = (rc == 0 and '"status": "healthy"' in stdout)
        self.log_result("API Health Check", "P0", success, stdout if success else stderr)
        return success

    def check_auth_flow(self):
        print("--- Checking Auth Flow (P0) ---")
        # Register
        json_data = json.dumps(TEST_USER)
        rc, stdout, stderr = self.run_command(f'curl -X POST {REG_URL} -H "Content-Type: application/json" -d \'{json_data}\'')
        
        if rc != 0:
            self.log_result("User Registration", "P0", False, stderr)
            return False

        # Extract Token (Assumes response contains a token field)
        try:
            data = json.loads(stdout)
            token = data.get("token") or data.get("access_token")
            if not token:
                self.log_result("Registration Token Extraction", "P0", False, "No token found in response")
                return False
            
            # Verify Token
            rc, stdout, stderr = self.run_command(f'curl -s -H "Authorization: Bearer {token}" {ME_URL}')
            success = (rc == 0 and TEST_USER["email"] in stdout)
            self.log_result("Auth Token Validation", "P0", success, stdout if success else stderr)
            return success
        except Exception as e:
            self.log_result("Auth Flow Parsing", "P0", False, str(e))
            return False

    def check_routing(self):
        print("--- Checking Routing (P1) ---")
        rc, stdout, stderr = self.run_command(f"curl -s -I {TOPOLOGY_URL}")
        success = (rc == 0 and "200 OK" in stdout)
        self.log_result("Topology Routing", "P1", success, stdout if success else stderr)
        return success

    def run_all(self):
        print(f"Starting Validation Suite for Build: {os.environ.get('BUILD_VERSION', 'Unknown')}")
        print(f"Start Time: {self.start_time}\n")
        
        infra_ok = self.check_infrastructure()
        if infra_ok:
            self.check_auth_flow()
            self.check_routing()

        # Summary
        print("\n" + "="*30)
        print("VALIDATION SUMMARY")
        print("="*30)
        for res in self.results:
            status = "✅ PASS" if res["success"] else "❌ FAIL"
            print(f"[{res['priority']}] {res['test_case']}: {status}")
            if not res["success"]:
                print(f"   Note: {res['note']}")

        # Export results
        with open("validation_results.json", "w") as f:
            json.dump(self.results, f, indent=2)
        print("\nFull report saved to validation_results.json")

if __name__ == "__main__":
    suite = ValidationSuite()
    suite.run_all()
