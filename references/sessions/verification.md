# Numbered feeds and reconciliation

## Walk

Use the authorised browser or connector through its own controls. The agent calls the host, the scripts process observations. Do not run historical commands, inspect application internals, inject page scripts, or open arbitrary links embedded in a message.

1. Confirm the actual conversation, workspace and selected branch. Record cutoff, title, stable thread ID and the first visible window. For Claude use the accessible chat feed and the visible “Message i of n” labels when present. Recheck the thread after navigation. Exclude sidebar items, duplicated accessibility headings, tool traces, hidden reasoning, menus and relative timestamps from message text. Keep exact public text, including code and tables where relevant. Unknown or folded portions remain gaps.
2. Record each window in its native numbering. Include noncontiguous mounted positions individually. Scroll backwards using the visible feed, retaining distinctive overlap. Expand safe earlier-message controls when appropriate. A visible message 1 while Load earlier remains available does not establish the beginning. Recheck at the physical start after loading, twice at the same total. Repeat at the actual end after the last total change. Recheck the first and last anchors. Never combine different branches.
3. On a total increase by d, previously seen i may become i+d only if shared turns agree. Check a distinctive overlap against its neighbours. Do not use the displayed ordinal as a durable ID. An edit, contraction, new tail, or ambiguous shift requires a separate pass frozen at the new cutoff. Preserve the old private observations. If the only overlap is generic, collect another window before accepting alignment.
4. Revisit every missing range with adjacent messages on both sides. If 15–17 are absent, capture 13–19. Repeated identical middle windows signal a stall. Return a bounded result with recovery location. A resumed run replays the event prefix, then checks the old anchor against the live page. Never splice a changed branch.
5. Verify speaker, ordered text and any omissions independently. Account completeness requires a bounded inventory. Full-visible applies to the observed message range only. Even when all positions are present, unread files, code, images, folds and excluded versions must be disclosed. If only a subset of text elements was captured, describe numbered coverage separately from transcript completeness.

## Executable protocol

Use scripts/sessions/acquire.py and the binding in acquisition.md. Retain existing window events for stable, sequential transcripts. For numbered UI threads use viewport events instead. Every event repeats scope, provider, route, tool and id. Add the following fields to a viewport event.

    {"kind":"viewport","verified":true,"branch":"active","total":10,
     "top":false,"bottom":true,"earlier":true,"later":false,
     "turns":[{"position":10,"role":"assistant","text":"The draft is ready.","attachments":["draft.md"]}]}

top and bottom refer to the actual feed scroll limits. earlier and later refer to remaining load controls. A position is one-based. Use optional source_id only for provider-stable identifiers. Use unknown for a genuinely unreadable role. Visible fallback keys derive from the speaker, normalized text, attachments and, for repeated text, adjacent context. They remain provisional. A repeated fallback key or inconsistent observation blocks that thread's automatic evidence emission. Do not use signatures as proof of speaker identity or import UI positions as source_id.

In coverage.json inspect work[].feed for total, observed, missing ranges, unread entries, changes, duplicates, provisional count, asset_counts, relevance, next and target. For an integrated callback, op read can include direction seek-start, fill or seek-end and an inclusive target pair. The driver has a finite budget. Resume with all prior events for this scope. Restart and stalled require a fresh pass or a declared gap. Evidence records are private. Compare unchanged anchors, changed paths and unobserved records using progress.json.

## Search relevance

Optionally add topics to the job, for example {"direct":["booking terms","renewal date"],"context":["offer","customer"],"noise":["holiday booking"]}. Supply page snippets as a map from returned key to visible snippet. Choose words for the actual question and languages. Match longer discriminating phrases first. Each tier reports its hits. Direct is a priority candidate, related a contextual lead, incidental a likely homonym, review mixed context and noise, unknown insufficient information. Inspect ambiguous results. Neither ranking nor recency adjudicates facts. Compare matched passages with the speaker, surrounding turns and file content. One technical homonym cannot exclude a whole conversation.

## Attachments and artifacts

Record safe display filenames from observed controls on the parent turn. Never put a signed URL in a filename. Keep duplicate names under distinct parents. Prefer a clearly labelled, non-mutating preview. Check visible title, selected revision, author, beginning, section coverage and end. For virtualized previews walk all available sections. Use page or time anchors for images, recordings and slides. Record unsupported formats and partial reading. Skip remote embeds, executable content, account switches, publishing and downloads outside the mandate. Close the preview and recheck the source identity.

The driver requests op preview only if inspect_assets is true and the name occurs in the job's asset_names allowlist. In a fileless agent follow the same scope. The host returns kind asset with the original binding, thread id, verified true, name and parent from the request or work[].feed.assets. The parent is the visible message signature. Use a stable precise label. If duplicate parent text and name make the reference ambiguous, hold it for review. Status choices are reference (automatic), missing, blocked, preview (include inspected text), complete-text (include text and boundaries true), or examined-bytes (supply actual byte count as bytes and lowercase SHA-256 as sha256). A blocked site ends that route. A preview digest describes only the supplied text. It does not certify file bytes. Preserve passage locators in private notes. Keep the original preview event when reporting an asset claim. A text-only range can pass while the evidence inventory separately flags unread files.

## Cross-provider review

Use only with permission to compare the named sources privately. Run each account separately first. Prepare a private JSON packet with combined_review true, scopes as an explicit list and sources as an array. Each source contains evidence (the relevant evidence.json entries) and claims (their reviewed --claims rows). Add venture, interval and unit strings to each claim. Normalize subject and property only after checking that the decision, responsible party, time, unit and affected object match. Use unknown if unresolved. Set exclusive true only for choices proven mutually exclusive for the same property and effective interval. Translate values consistently while keeping quotes in the original language.

    python3 -B scripts/sessions/review.py packet.json comparison.json

The output retains scoped source anchors and flags differing values, incompatible exclusive choices, possible copies, supersession, changed sources and missing authority. A shared quotation is not independent confirmation. Check differently bounded intervals for partial overlap manually, splitting them into comparable periods before review. Treat proposed actions, adopted decisions, reported execution, verified effects and implementation files independently. Review the exact cited passages before explaining any apparent conflict. A claim never changes operational state.

Run python3 -B -m unittest discover -s scripts from the skill folder for regression tests. No live credentials, private transcripts or outside libraries are required.
