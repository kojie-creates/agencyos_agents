// Using relative path from package.json exports for CommonJS require
const { createClient } = require("@supabase/supabase-js");

async function seedDemoData() {
    const SUPABASE_URL = "https://upqbjkgdiohyfoqzamkh.supabase.co";
    const API_KEY = process.env.SUPABASE_SERVICE_ROLE_KEY || "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTkzNTMxMjg1MCwiZXhwIjoyMDA5MDg4ODUwfQ.xLKh2ejcNelUCSFpLzFgclmpw9uM7GBPvfil2SVxc6Q";
    
    const client = createClient(SUPABASE_URL, API_KEY);

    console.log("📦 Seeding DEMO data via Supabase SDK...\n");

    const users = [
        { username: "alice.security", email: "alice@agencyos.com", role: "approver", department: "Security", status: "active" },
        { username: "bob.compliance", email: "bob@agencyos.com", role: "compliance_officer", department: "Compliance", status: "active" },
        { username: "charlie.devops", email: "charlie@agencyos.com", role: "developer", department: "Engineering", status: "active" },
        { username: "diana.analyst", email: "diana@agencyos.com", role: "analyst", department: "Data Science", status: "active" }
    ];

    console.log("Inserting 4 demo users...");
    const usersResult = await client.from("users").insert(users);
    console.log(`  ✅ Inserted ${usersResult.data.length} demo users\n`);

    const pendingRequests = [
        { request_type: "deploy_production", action_hash: "abc123demo-deploy-xxxxxx", actor_id: "charlie.devops", scope: { resource: "api-server", environment: "production", operation: "deploy" }, risk_level: 3, submitted_at: new Date().toISOString(), status: "pending", description: "Deploy v2.1.0 API" },
        { request_type: "access_secrets", action_hash: "xyz789demo-secrets-xxxxxx", actor_id: "charlie.devops", scope: { resource: "vault-secrets", environment: "production", operation: "read_write" }, risk_level: 5, submitted_at: new Date().toISOString(), status: "pending", description: "Access secret vault" },
        { request_type: "database_migration", action_hash: "def456demo-migrate-xxxxxx", actor_id: "alice.security", scope: { resource: "users_db", environment: "production", operation: "schema_migration" }, risk_level: 2, submitted_at: new Date().toISOString(), status: "pending", description: "Add audit columns" }
    ];

    console.log("Inserting 3 demo pending requests...");
    const requestsResult = await client.from("pending_requests").insert(pendingRequests);
    console.log(`  ✅ Inserted ${requestsResult.data.length} demo requests\n`);

    const evidenceItems = [
        { action_hash: pendingRequests[0].action_hash, evidence_type: "deployment_plan", file_path: "/artifacts/deploy-v2.1.0.yaml", created_by: "charlie.devops", submitted_at: new Date().toISOString(), size_bytes: 45678, checksum: "checksum-1", status: "verified", description: "Deployment manifest for v2.1.0" },
        { action_hash: pendingRequests[0].action_hash, evidence_type: "security_scan", file_path: "/artifacts/security-scan.json", created_by: "diana.analyst", submitted_at: new Date().toISOString(), size_bytes: 123456, checksum: "checksum-2", status: "verified", description: "Security scan - 0 critical issues" },
        { action_hash: pendingRequests[1].action_hash, evidence_type: "audit_log", file_path: "/artifacts/secret-access.log", created_by: "bob.compliance", submitted_at: new Date().toISOString(), size_bytes: 2345, checksum: "checksum-3", status: "pending_review", description: "Secret access audit log" },
        { action_hash: pendingRequests[2].action_hash, evidence_type: "migration_script", file_path: "/artifacts/migrate-sql.sql", created_by: "alice.security", submitted_at: new Date().toISOString(), size_bytes: 8765, checksum: "checksum-4", status: "verified", description: "Migration with audit columns" }
    ];

    console.log("Inserting 4 demo evidence items...");
    const evidenceResult = await client.from("evidence_items").insert(evidenceItems);
    console.log(`  ✅ Inserted ${evidenceResult.data.length} demo evidence items\n`);

    console.log("=".repeat(70));
    console.log("  🎉 SEED DATA COMPLETE!");
    console.log("=".repeat(70));
    console.log("\n📋 Dashboard available at: http://localhost:8090");
}

seedDemoData().catch(e => {
    console.error("Error:", e.message);
});
