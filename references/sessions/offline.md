# Optional offline evidence adapter

Use only when a scoped private transcript capture is requested or the user supplies an export for local analysis and the host permits private working files. Otherwise perform the same analysis in context and return only necessary evidence. No script is required in a browser-only session.

Run Python 3.10+ from this skill directory. Input may be JSON, an export ZIP containing conversations.json or numbered conversations fragments, or a browser capture created under the caller's approved scope. Schema detection is conservative. These are recognised export shapes, not promised vendor APIs. Never execute archive entries. Limit per input is 192 MiB for conversation JSON. For larger inputs request smaller permitted batches or use an approved host splitter. Use private, access-controlled scratch. Never save the user's raw data inside the skill.

    python3 -B scripts/sessions/sessions.py archive.zip --scope accountA.projectB --list
    python3 -B scripts/sessions/sessions.py archive.zip --scope accountA.projectB --thread chatgpt/THREAD_ID --out batch1
    python3 -B scripts/sessions/sessions.py capture.json --scope accountA.projectB --thread claude/THREAD_ID --prior batch1/progress.json --out batch2

Use --list only for authorised title inventory. Replace --thread with repeated selectors or --all-in-scope only for fully authorised inputs. Separate account or project scopes. The scope string is a partition label, not an access check. JSON records contain sensitive text. Keep outputs private, release only requested derivatives and apply the host's retention rules.

For visible pages, create one object per conversation in a JSON array. Example shape:

    [{"provider":"claude","id":"observed-id","title":"Issue 42","start":true,"end":false,"continuous":true,"gaps":["earlier attachment unavailable"],"turns":[{"id":"observed-message-or-scoped-anchor","role":"user","time":null,"text":"Hold the issue.","attachments":[]}]}]

Only attest boundaries that were observed. Remove overlap before combining windows. Use the same stable message IDs across windows and reruns. For a provisional locator explain it in gaps. For a fork use a different scoped thread ID and preserve its parent in the private notes. Never fabricate message contents to satisfy a schema.

Read inventory.json for ordered anchors and scope gaps, evidence.json for messages, progress.json for changed or unobserved anchors. A missing anchor can reflect a narrower input batch. It never proves deletion. Save a separate worklist cursor for browser pagination. Revisit changed IDs, order and branch changes. Discard no prior decision solely because it was absent in a later capture.

To bind agent-reviewed assertions pass --claims proposed.json with the same input selection and a fresh --out directory. Supply an array with id, subject, property, value, status, anchor, digest and exact quote, all strings. Use the evidence anchor and digest of the turn, and the status vocabulary from evidence.md or open-question or constraint. Split assertions supported by several speakers, then join in the interpretation. The validator checks role, anchors, matching text and uniqueness. It cannot verify semantic entailment, user authority, truth or external outcome.

For LeanOS Hoover, admit the private records.json as an authorised JSON table in a separate evidence root. Map subject from $subject, occurrence from $id and take $value under a literal property guarded by where on property and status. Allow report only. Keep $anchor, $digest, $message, $thread and $quote available for review, outside public packets. Preserve the evidence digest and old input if later records supersede it. The host chooses audience and confirms the actual receiving contract. Use a bounded in-chat table with the same fields when files are unavailable.

## Scoped discovery and branches

    python3 -B scripts/sessions/sessions.py history.zip --scope A.project --find sponsor --find спонсор

Repeated --find searches title and readable message text with Unicode case folding and OR. Only use across an authorised search scope. Review coverage warnings on stderr. Match results are candidates. Select the reviewed keys for extraction. Use --list for a complete supplied inventory. Project and date filtering remain the agent's responsibility. The input must already respect the authorised account.

ChatGPT uses mapping and current_node. Claude uses chat_messages, including structured text blocks and explicit parent relationships. Grok accepts observed prod-grok-backend.json archives or equivalent JSON with conversations and wrapped or flat responses. It follows leaf_response_id or a unique connected tip. Mongo date wrappers may retain millisecond strings. Confirm units before interpreting. For linked Claude or Grok trees with multiple tips and no selection only the common prefix is eligible. Divergent paths remain under review. Unknown formats require a selected transcript. Alternate nodes are counted separately. Never infer a decision from an excluded branch. Only conversation members are read from ZIPs. No uploaded media, profile or session metadata is required.

Grok shapes are best-effort compatibility based on [observed export examples](https://portable-ai-memory.org/providers/grok/) and [field descriptions](https://modelbrain.net/articles/how-to-export-grok-conversations.html). They are not a vendor schema guarantee.
