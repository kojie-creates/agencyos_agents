#!/bin/bash
# Phase 1: Install development tooling and pre-commit hooks
# Run once at project initialization or after cloning

set -e

echo "🔧 Setting up development environment..."

# Create virtual environment if needed
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

# Activate virtual environment
source .venv/bin/activate

# Install pre-commit tooling
echo "Installing pre-commit hooks..."
pip install --upgrade pip
pip install pre-commit mypy ruff detect-secrets

# Initialize git hooks
echo "Initializing pre-commit hooks..."
pre-commit install

# Generate secrets baseline (if not exists)
if [ ! -f ".secrets.baseline" ]; then
    echo "Generating secrets detection baseline..."
    echo "# Secrets detection baseline - do not modify manually" > .secrets.baseline
    echo "[secrets]" >> .secrets.baseline
    echo "\"api_key\" = true" >> .secrets.baseline
    echo "\"apikey\" = true" >> .secrets.baseline
    echo "\"secret\" = true" >> .secrets.baseline
    echo "\"password\" = true" >> .secrets.baseline
    echo "\"auth\" = true" >> .secrets.baseline
    echo "\"token\" = true" >> .secrets.baseline
    echo "\"access_token\" = true" >> .secrets.baseline
    echo "\"refresh_token\" = true" >> .secrets.baseline
    echo "\"private_key\" = true" >> .secrets.baseline
fi

# Run initial pre-commit on all files to populate baseline
echo "Running pre-commit hooks on all files..."
pre-commit run --all-files || echo "Some hooks failed (expected for large repo)"

echo ""
echo "✅ Development environment setup complete!"
echo ""
echo "Next steps:"
echo "  - Run tests: pytest tests/"
echo "  - Install hooks: git init && pre-commit install (if not done)"
echo "  - Lint locally: ruff check . || mypy src/ (or run pre-commit)"
