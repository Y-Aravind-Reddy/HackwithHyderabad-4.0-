# Demo script (about 3 minutes)

**Setup before recording:** Hindsight running, app running on http://localhost:8000, seed history loaded (`python -m scripts.seed_history --reset`), browser at full screen. Select **Northwind Freight Co.** in the left panel.

Read the on-screen cues in brackets. Type the prompts exactly as written.

---

### 0:00 – 0:25 · Hook and setup

**Say:** "This is a sales agent that remembers every call. Most AI assistants forget the account the moment the chat ends. This one keeps its history in Hindsight, and I'll show you what that changes."

**Point out:** the account list on the left (three fictional accounts), and the deal profile for Northwind: $420k, negotiation stage, competitor RouteGrid. The status pill at the top says "server ready".

---

### 0:25 – 1:05 · Without memory

**Click** the **Without memory** mode.

**Type:**
```
What should I prepare before my call with Marcus Lee tomorrow?
```

**Say:** "This is the baseline. The agent has the CRM record and nothing else."

**Point out:** the answer is a sensible checklist that could fit any deal. The tag under the answer says "without memory" and recalled count is zero. Nothing from the earlier calls appears.

---

### 1:05 – 1:55 · With memory

**Click** the **With memory** mode, then send the same question again.

**Say:** "Same question, same model. Now the agent recalls relevant history from Hindsight before it answers."

**Point out:**
- The answer names Marcus's objection to per-seat pricing and the $560k list figure.
- It cites numbered history items such as `[M1]`.
- The **Memory** panel on the right lists the recalled memories with their dates and topics, and marks the ones used in the answer.
- The **Retained in Hindsight** section below shows that the rep's question was saved to the account's memory bank.

---

### 1:55 – 2:35 · Side by side and a second account

**Click** **Side by side**, then type:
```
Procurement wants another discount. What is our position?
```
after first selecting **Helix Diagnostics** in the left panel.

**Say:** "Side by side makes the difference visible in one view. The left column is the CRM record only. The right column uses memory."

**Point out:** the right column cites the 25% request, the rep's 10% approval limit, and the Clarion on-prem pitch. The left column gives a generic discount answer. Each account has its own memory bank, so Helix history never appears under Northwind.

---

### 2:35 – 3:00 · Learning, and reset

**Say:** "Each question a rep asks is retained as a note, so the history keeps growing with what the team is working on. The agent's own answers are not stored, so the memory does not fill up with copies of itself."

**Click** **Reset memory for this account** (confirm the dialog on Helix). **Point out:** the retained list empties, and "With memory" now behaves like the baseline for that account. The CRM profile remains.

**Close:** "Hindsight handles storage, recall, and per-account isolation. The app keeps the memory behind one interface, so the agent code does not depend on it. Everything runs on Groq, and the project deploys as one Docker image."

---

**Recording notes**
- Keep answers on screen for a moment before scrolling. Judges read the citations.
- If an answer is slow, say "the model is thinking" and keep talking about the memory panel.
- If Hindsight is unreachable, the page shows a warning banner. Do not record until the status pill is green.
