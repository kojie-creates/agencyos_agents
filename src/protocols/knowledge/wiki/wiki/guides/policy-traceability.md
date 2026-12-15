# Policy Traceability

## What this is
A map showing the connections between your organisation's policies and the compliance rules in the OBEXGATE engine — so you can see which policies back up which rules, and audit the chain of authority.

## How to get here
Click **Policy Traceability** in the left navigation menu.

## Key terms explained

- **Policy** — An internal document or decision (e.g. "credit-policy-v2") that authorises a rule to be enforced.
- **Rule** — A compliance check in the OBEXGATE engine (e.g. "TRANSPARENCY-001"). Rules must be backed by a policy to be considered authoritative.
- **Binding** — The formal link between a policy and a rule. A binding records which version of the policy backs which version of the rule.
- **Supersede** — Replacing an old binding with a new one when a policy is updated. The old binding is retired and a new one is created.
- **Retire** — Marking a binding as no longer active (e.g. when a policy is withdrawn).
- **Policy suggester** — An AI-assisted tool that suggests which rules are most relevant for a given policy description.

## Steps

### Viewing the map

1. **Summary counts** — At the top of the page, three numbers show: total distinct policies, total rules, and total active bindings.

2. **Policy view** — A list of policies. Each policy row can be expanded to show all the rules it is currently bound to.

3. **Rule view** — A list of rules. Each rule row can be expanded to show all the policies currently backing it.

4. **Expanding a row** — Click a policy or rule row to expand it and see its bindings. Each binding shows policy ID, policy version, rule ID, rule version, created date, and status.

5. **Refresh button** — Reloads the binding map from the server.

### Creating a binding

6. **+ New Binding button** — Opens the binding creation form.

7. **Rule ID dropdown** — Select the rule you want to bind. The dropdown lists all available runtime rules.

8. **Rule Version field** — The version of the rule (e.g. "1.0").

9. **Policy ID field** — The identifier of your internal policy document (e.g. "credit-policy-v2").

10. **Policy Version field** — The version of the policy document.

11. **Create Binding button** — Saves the new binding. A success confirmation appears.

12. **Cancel button** — Closes the form without saving.

### Revising a binding

13. **Edit button** on an existing binding — Opens a form to update the policy version. Use this when a policy document has been updated.

14. **New Policy Version field** — Enter the updated version number.

15. **Save Revision button** — Creates a new binding with the updated version and marks the old binding as superseded.

### Retiring a binding

16. **Retire button** on a binding — Marks the binding as inactive. A confirmation prompt appears. Use this when a policy is withdrawn.

### Policy suggester

17. **Suggest Rules button** (sparkle icon) — Opens the policy suggester.

18. **Policy description field** — Describe your policy in plain English.

19. **Get Suggestions button** — Returns a list of rules that may be relevant to your policy description.

## What the statuses mean

| Binding status | Meaning |
|---|---|
| Active | This binding is currently in force. The rule is backed by this policy. |
| Superseded | A newer version of the policy now backs this rule. This binding is historical. |
| Retired | The binding has been manually deactivated. |

## If something goes wrong

**Binding creation fails**
Check that the Rule ID and Policy ID fields are filled in correctly. If a conflicting binding already exists, you may need to retire the old one first.

**Page fails to load**
Click the Refresh button. If the error persists, contact your administrator.

**Suggester returns no results**
The description may not match any known rule patterns. Try rephrasing your policy description, or browse the Runtime Rules page to find relevant rules manually.
