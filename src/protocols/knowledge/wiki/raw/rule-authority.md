# Rule Authority

## What this is
A form for injecting a signed authority declaration into the OBEXGATE rules engine — formally recording which external body or regulation authorises a specific compliance rule.

## How to get here
Click **Rule Authority** in the left navigation menu.

## Key terms explained

- **Rule authority declaration** — A formal statement that says "this rule is required by this authority". It connects a rule ID to an external regulatory body or legal document.
- **Authority ID** — The identifier of the body granting authority (e.g. `ICO`, `FCA`, `EU-AI-ACT`).
- **Authority document** — The specific document or article that requires the rule (e.g. `EU AI Act Article 9`).
- **Jurisdiction** — The geographic or legal area where this authority applies (e.g. `EU`, `UK`, `US-Federal`).
- **Signature** — A cryptographic or manual signature that verifies this declaration. Used to prevent unauthorised rule modifications.
- **Module name** — The rules engine module this declaration should be applied to. Default is `external`.

## Steps

### Injecting a rule authority

1. **Rule ID field** (required) — The identifier of the rule you are providing authority for (e.g. `TRANSPARENCY-001`). This must match a rule that exists in the system.

2. **Authority ID field** (required) — The identifier of the authority (e.g. `EU-AI-ACT`, `ICO`, `FCA`).

3. **Authority Document field** (required) — The specific document, article, or policy that requires this rule (e.g. `EU AI Act Article 13 — Transparency Obligations`).

4. **Jurisdiction field** (required) — Where this authority applies (e.g. `EU`, `UK`, `US`).

5. **Signature field** (required) — A verification string or hash confirming the declaration is authorised. Your administrator will tell you what to enter here.

6. **Module Name field** — Defaults to `external`. Only change this if instructed by your administrator.

7. **Inject Authority button** — Submits the declaration. The button shows a spinner while processing.

8. **Success banner** — A green banner appears if the injection succeeded, showing the rule ID, authority, and a confirmation code.

9. **Error banner** — A red banner appears if the injection failed, with an error message.

10. **Reset button** (circular arrows icon) — Clears the form so you can enter a new declaration.

### Viewing injected rules

11. **Injected rules list** — Below the form, a table shows all declarations you have injected during this session. Each entry shows:
    - Rule ID
    - Authority ID
    - Jurisdiction
    - Time of injection

## If something goes wrong

**"Injection failed" error**
Common causes: the rule ID does not exist, the signature is invalid, or a conflicting authority already exists for this rule. Double-check all fields and contact your administrator if you are unsure of the correct values.

**Form clears but nothing appears in the injected list**
This means the injection itself failed. Check for an error banner at the top of the form.

**Module Name — what should I enter?**
Leave it as `external` unless your administrator has told you to use a specific module name. Incorrect module names will cause the injection to fail silently or apply to the wrong engine.
