# AgencyOS Compliance Dashboard

A React-based UI for managing compliance approvals, evidence review, and user management.

## Features

- **Compliance Requests Queue**: View and manage pending approval requests
- **Evidence Repository**: Browse and verify compliance artifacts
- **User Management**: Admin interface for approver configuration
- **Real-time Status**: Live dashboard with approval metrics

## Tech Stack

- React 18
- Supabase (database & authentication)
- Tailwind CSS (styling)

## Getting Started

```bash
# Install dependencies
cd client
npm install

# Set up environment
cp .env.example .env
# Edit .env with your Supabase credentials

# Start development server
npm start
```

The app will open at http://localhost:3000

## Building for Production

```bash
npm run build
# Output in client/build/
```

Deploy by serving `client/build/` with any static file server.

## Deployment Targets

1. **Docker**: Copy to container, serve via nginx/Apache
2. **Vercel/Netlify**: Upload `client/build/` or use vercel deploy
3. **Nginx**: Place in document root, configure reverse proxy for API calls

## Security Notes

- Supabase credentials are stored in `.env` (never commit to git)
- Production builds strip environment variables; use deployment platform secrets
- JWT tokens expire after 15 minutes (ADR-020 policy)

## ADR-020 Compliance

This UI adheres to the Authorization Configuration:
- Approvers: security.oncall@agencyos.com,compliance.officer@agencyos.com
- Risk threshold: 3
- JWT lifetime: 15 minutes
- IdP: Supabase
