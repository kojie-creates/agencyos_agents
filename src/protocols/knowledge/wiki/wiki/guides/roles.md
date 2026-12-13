# Roles

## What this is
The user and role management screen where administrators can create and manage user accounts, assign roles, reset passwords, and manage API keys.

## How to get here
Click **Roles** in the left navigation menu. This page is only visible to users with an administrator role.

## Key terms explained

- **Role** — A set of permissions that controls what a user can see and do (e.g. "Admin", "Reviewer", "Viewer").
- **User** — A person who has an account in the system.
- **API key** — A secret code used by external systems or developers to connect to the OBEXGATE API without logging in manually.
- **Credential** — The password for a user account. Administrators can reset this if a user is locked out.

## Steps

### Viewing roles and users

1. **Roles list** — Each role is shown as a row. Click a role row to expand it and see which users currently have that role.

2. **Users within a role** — When expanded, the role shows a list of users assigned to it. Each user entry shows their name and email.

3. **Refresh button** — Reloads the roles and user list.

### Creating a new user

4. **+ Create User button** — Opens the create user form.

5. **Name field** — The user's full name.

6. **Email field** — The user's email address. This is used to log in.

7. **Password field** — An initial password for the user. The user can change it later.

8. **Role dropdown** — The role to assign to this user.

9. **Create User button** — Saves the new user. A brief confirmation message (toast) appears at the top of the screen.

10. **Cancel button** — Closes the form without saving.

### Assigning or removing a role

11. **Assign Role button** on a user — Opens a dropdown to add a role to this user.

12. **Remove button** next to a role on a user — Removes that role from the user. A confirmation prompt may appear.

### Editing a user

13. **Edit button** (pencil icon) on a user row — Opens an edit form.

14. **Name and Email fields** — Update the user's name or email.

15. **Save button** — Saves the changes.

### Resetting a password

16. **Reset Credential button** (key icon) on a user row — Opens a form to set a new password for this user.

17. **New Password field** — Type the new password.

18. **Save button** — Sets the new password. The user will need to use this new password at their next login.

### Deactivating or deleting a user

19. **Deactivate button** — Disables the user's account without deleting it. They cannot log in but their data is preserved.

20. **Delete button** (bin icon) — Permanently removes the user account. A confirmation dialog appears requiring you to type the user's email address before deletion proceeds.

### Managing API keys

21. **API Key section** — Near the bottom of the page, or accessible via a button.

22. **API Key input field** — Enter or paste an API key.

23. **Show / Hide button** (eye icon) — Toggles visibility of the key value.

24. **Save button** — Stores the API key.

25. **Clear button** — Removes the stored API key.

## If something goes wrong

**Create User fails**
The email address may already be in use, or a required field is empty. Read the error message and correct the field.

**Role assignment shows an error**
The user may already have this role, or the role may not exist. Refresh the page and try again.

**Delete requires typing the email — why?**
This is a safety check to prevent accidental deletion. Type the user's email exactly as shown and then confirm.

**API key not accepted by the system**
Ensure you are entering the correct key. API keys are case-sensitive. Contact your administrator if you do not have a valid key.
