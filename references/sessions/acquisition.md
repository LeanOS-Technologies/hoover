# Acquisition contract

Use the host agent as the tool caller. The three interfaces are native conversation retrieval, browser traversal and supplied exports. Plugins are transports for the first two. Never assume installation, site access, read scope or completeness from the presence of a tool.

## Bind and run

1. Discover available tools by operation. Record source provider, account/workspace alias, project, topic, time interval and cutoff. Keep each access boundary in its own scope. Confirm intended recipient before moving private material between providers. Prefer an explicitly selected route.
2. For **native** retrieval call the host's history search with the narrow subject and variants. Where a connected plugin exposes authorised list/search and get/read, select it for that capability. Use only operations documented by the live host. Request one page, resolve observed thread IDs, read the first candidate, verify workspace and actual speaker-attributed messages, then follow available continuation handles. Never call write, export initiation, sharing or sync operations. If a tool returns only summaries, record leads without manufacturing messages or IDs. If there is no ID, keep a local unresolved lead separately. No cross-run matching on that lead alone.
3. For **browser** access use the host's connected browser plugin or permitted selected-tab tools. Follow [walk](walk.md). Read-only tab tools cannot navigate. If available, use the profile the user selected and the app's own search and project lists. For each window check observed thread and active branch. Require one or more overlapping turns when scrolling. Never copy browser internals or signed URLs. End a denied route immediately and record the reason. Do not defeat site restrictions with another browser or endpoint.
4. For **exports**, [read offline](offline.md). For large authorised inventories begin with --list or --find. Verify a sample against the visible source when possible. Resolve current branch, missing nodes, attachment gaps and date ambiguity. Treat the export as a snapshot. Later activity needs separate coverage.
5. Combine authorised routes only within one scope. Prefer stable message IDs. Same IDs and exact evidence collapse. Missing timestamps or different text can create disputed identities. Inspect the source before resolving. With different identifiers compare speaker, original passage, neighbouring turns and branch, then record a reviewed equivalence or leave both unresolved. Never add route totals blindly. Hold byte-verified and provisional records apart. Reconcile using [evidence](evidence.md).
6. Report inventory denominator by source, stops, unvisited keys, coverage gaps, last confirmed anchor and resume action. An exhausted search remains a shortlist. Full-visible applies to a specific observed branch only. No result proves account completeness by itself.

## Agent bridge

In a fileless host maintain this worklist in context. In authorised private scratch write a JSON job and append evidence events from tool results. Never store raw logs in the installed folder. A binding contains scope, provider (chatgpt, claude, grok or other), route (native, plugin, browser), and tool (observed tool alias). Each event must repeat the binding after checking the source. Use plugin for a record connector and browser for a browser plugin. Example with fictional values:

    {"job":{"scope":"A.project","provider":"claude","route":"plugin","tool":"reader","mode":"search","query":"issue 42"},
     "events":[
      {"scope":"A.project","provider":"claude","route":"plugin","tool":"reader","kind":"page","keys":["t1","t2"],"end":true},
      {"scope":"A.project","provider":"claude","route":"plugin","tool":"reader","kind":"window","id":"t1","verified":true,"format":"messages","start":true,"end":true,"stable":true,"continuous":true,"turns":[{"id":"m1","role":"user","text":"Hold issue 42."}]},
      {"scope":"A.project","provider":"claude","route":"plugin","tool":"reader","kind":"gap","id":"t2","reason":"summary"}]}

Modes are search, enumerate, selected. For selected include selected array of scoped IDs and skip pages. For pages with more results use cursor as a safe local page alias. Never persist authentication or opaque bearer tokens. For windows supply branch when known. stable requires observed durable IDs. Supply attachments as safe filenames. Stop events have kind stop and reason denied, login, wrong-scope, unavailable, stalled or error. Gaps additionally accept summary, no-fetch, missing, branch, attachment or truncated. Save after each batch and use new output directories.

    python3 -B scripts/sessions/acquire.py log.json --out batch
    python3 -B scripts/sessions/acquire.py extended-log.json --prior batch/progress.json --out resumed
    python3 -B scripts/sessions/sessions.py batch/capture.json conversations.json --scope A.project --thread claude/t1 --out joined

Keep the full authorised event prefix on resume. For changed or disputed evidence restart the affected thread separately, retaining prior evidence. coverage.json describes the route. inventory.json and evidence.json describe readable input. progress.json tracks changes. Never promote a disputed turn. Use --claims on the joined input after review.

In a Python-integrated host, import acquire from scripts and call drive(job, read, budget=50, history=events). The approved host callback receives a dict with op search or enumerate plus cursor and query, or op read plus id and after (inclusive). Return one bound event per call. The driver returns events and state. Start with an empty list. Persist events privately to resume. This callback is optional. In ordinary chat execute each operation through host tools directly. The scripts cannot independently operate a browser or attest that the agent supplied genuine messages.
