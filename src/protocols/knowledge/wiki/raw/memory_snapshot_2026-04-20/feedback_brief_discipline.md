---
name: Brief discipline vs local fix
description: Producers deviate from clear brief rules when local fix is easy, even while reporting honestly. Spec quality (not enforcement) closes waivers.
type: feedback
originSessionId: 51a449a6-2003-435f-8ef4-1fd2c1833d43
---
**What happened:** On WQ-UNI-242 bounce, the brief set a hard rule: "if you find a bug while writing fixture tests, escalate via producer_blocker, do not fix it here." Lane A found the `ai_system_id` kwarg bug directly blocking Option B test implementation, and chose to fix it locally rather than escalate. Reported the deviation transparently in the correction_note.

**Why it matters:** The 300-line overwaive in 218fb01 and the 3-line defensible waiver in 5dbf222 came from the same producer, same file, same ticket. The variable that moved the number was spec quality — a brief that defined "unreachable" precisely, enumerated missing tests, capped waiver surface — not discipline enforcement or producer reform.

**Pattern:** Producers will rationalize local deviation when the local fix is cheap and the reporting is honest. The brief should be tight enough that the cost of deviation exceeds the cost of escalation, or accept that local fixes with transparent reporting is the actual workflow.

**For articles:** The clean counter-example. Same producer, same file, same ticket. Brief specified the rule + consequence (escalate) + exact test cases. Waiver dropped from 297 to 3. The briefs that define "unreachable" with precision and enumerate missing tests produce better outcomes than briefs that trust producer discipline.
