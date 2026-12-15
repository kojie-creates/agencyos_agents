"""
Knowledge Linker Entry Point Script
Location: C:/Users/felix/Desktop/workspace/agencyos_agents/src/services/knowledge_linker_entry.py
"""

import os
import sys
from typing import Optional

# Add src to Python path for imports
sys.path.insert(0, "/src")

try:
    from src.services.knowledge_linker.KnowledgeLinker import KnowledgeLinker

    def main():
        """Main entry point for knowledge linker service"""

        # Load environment variables
        staging_dir = os.getenv("VAULT_STAGING_DIR", "temp_vault_staging")

        print("=" * 70)
        print("AGENCYOS KNOWLEDGE LINKER SERVICE - BOOTSTRAP")
        print("Per ADR-002: Agent Runner Service (Decoupling Pattern)")
        print("=" * 70)

        # Initialize KnowledgeLinker with database gateway
        try:
            from src.core.db_gateway import SupabaseDatabaseGateway

            db_gateway = SupabaseDatabaseGateway()

            knowledge_linker = KnowledgeLinker(staging_dir=staging_dir)

            print(f"[KNOWLEDGE] Initialized with staging dir: {staging_dir}")
            print("[KNOWLEDGE] Ready for artifact generation")

        except ImportError as e:
            print(f"❌ Import error: {e}")
            print("[KNOWLEDGE] Running in minimal mode (no database integration)")
            return

        # Run service loop or single processing
        try:
            while True:
                import time

                print("[KNOWLEDGE] Waiting for state transition notifications...")

                # Check for new artifacts to generate
                # This could be triggered by RabbitMQ messages or direct calls

                # Sleep and check periodically (adjust interval as needed)
                time.sleep(30)  # Check every 30 seconds

        except KeyboardInterrupt:
            print("\n[KNOWLEDGE] Shutting down gracefully...")

        finally:
            connection = getattr(locals().get("db_gateway"), "connection", None)
            if connection is not None:
                try:
                    connection.close()
                except Exception as e:
                    pass  # Ignore connection errors during shutdown

    if __name__ == "__main__":
        main()

except Exception as e:
    print(f"❌ Fatal error in knowledge linker service: {e}")
    import traceback

    traceback.print_exc()
