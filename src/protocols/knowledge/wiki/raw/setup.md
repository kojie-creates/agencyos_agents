# Setup

## What this is
A one-time screen for creating the very first system administrator account when OBEXGATE is installed for the first time. It only appears before any accounts exist.

## How to get here
This page is only accessible when OBEXGATE has just been installed and no administrator account has been created yet. It is available at the `/setup` URL. After setup is complete, this page redirects to the login screen and cannot be accessed again.

## Key terms explained

- **Super-admin** — The top-level administrator account for the entire OBEXGATE deployment. This account can create and manage all organisations.
- **Name** — The display name for the administrator (e.g. "Alice Johnson").
- **Email** — The email address used to log in with this account.
- **Password** — The secure password for this account. Choose something strong.

## Steps

1. **Name field** (required) — Enter the full name for the administrator account.

2. **Email field** (required) — Enter the email address that will be used to log in.

3. **Password field** (required) — Choose a password for this account. Use a combination of letters, numbers, and symbols for security.

4. **Create Super-Admin button** — Submits the form and creates the account. The button shows "Creating..." while processing.

5. **After creation** — You are automatically redirected to the Login page. Use the email and password you just entered to sign in.

## If something goes wrong

**Error banner appears**
Read the error message. Common causes are: the email address is already in use (try a different address), a required field is empty, or there was a server error (try again).

**Page does not load at all**
OBEXGATE may not be running correctly. Contact your system administrator or the person who deployed the system.

**Page redirects away immediately**
A super-admin account already exists. This setup page can only be used once. Log in using the existing administrator credentials.
