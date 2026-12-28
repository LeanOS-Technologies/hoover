# Evidence and operational reconstruction

## Objects and laws

Let B = (provider, account grant, route). A message anchor A = SHA256(canonical JSON of [provider, account grant, source ID]). The projection digest D covers the normalised observation. Evidence E = (B,A,D,passage). Digests detect projection changes, they do not authenticate authors. A local fallback uses selected message fields and is weaker than a provider ID. Keep source locations and original files available under the owner's retention policy.

Merge observations by union of (A,D). Repeated pairs add no new content. Different D at the same A in one capture are disputed. Across runs changed D requires revalidation. Missing from a later result means unobserved. Keep evidence separate from the current operational view. Use the latest supported state with unresolved alternatives visible. Never allow mailbox order to settle a contradiction.

Provider thread membership, reply edges and topic are different relations. Match In-Reply-To to a unique Message-ID. References alone gives a candidate. Check cycles and gaps before relying on a path. reply_components groups connected explicit links, including singleton messages. Reused subjects and forwarded quotations cannot establish a parent. Retain parallel proposals on different branches. Distinguish sent time, received time, event date and effective period. Unknown offsets sort last for display only.

Relationships count address appearances in sender, author, recipient, copy and reply roles. Confirm aliases and delegated authority separately. Lowercase address keys are discovery aids. Never merge organisations by domain, infer authority from a signature or assume a copied recipient accepted anything.

## Extraction procedure

For each exchange, identify the venture, people, object, question and current evidence boundary. Read independent paragraphs in the original language. Verify speaker, negation, scope, quantity, currency, unit, deadline, time zone, contingency and references. Separate one property per claim. Preserve original wording in the private quote and use a separate value for interpretation. Review forwards, interleaved responses, signatures, invisible formatting and attachment-only content against originals. Automatic segmentation and lead words can miss these. Reactions and receipts acknowledge communication only. Drafts and automated replies have separate dispositions. Raw EML may omit draft status, verify its source folder.

| Observation | How to treat it | What resolves it |
|---|---|---|
| Asked for a price | request | responsive terms |
| Offered a slot subject to approval | proposal | explicit approval of the same version |
| Promised to send material | intent or supported commitment candidate | actor, authority, terms and conditions |
| Replied yes after changed terms | ambiguous until referent verified | exact branch, terms and speaker |
| New date or cancellation | competing event | authority, scope and effective date |
| Reported sending or paying | reported-action | delivery log or ledger |
| Silence | unanswered in observed scope | check coverage and later exchanges |
| Invoice or agreement attached | asset reference | inspect authorised file and verify counterparties |

For each open item derive who owes what to whom, earliest actionable date, dependencies, due date, blocking evidence, responsible worker and minimal safe next step. Use unknown where needed. Resolve relative dates only from a reliable local reference. A missed deadline requires a known due time and an explicit as-of time. Report outside-scope completion as unknown. Search for superseding mail before proposing follow-up. Never execute the action.

## Validation and handoff

result.json is private. It contains messages, locations, relationships, provider threads, reply components, edges, assets, leads, copies, gaps, delta, review and records. progress.json contains digests and possibly sensitive cursors. READY is the digest of the decoded result. records.json contains the submitted interpretations with source pointers. Empty records means no claims were submitted. A run without errors does not certify mailbox coverage.

Build a JSON array for --claims using full anchor and digest from each message. These examples use symbolic hash placeholders.

```json
[
 {"id":"offer","anchor":"A","digest":"D1","quote":"I offer the Friday slot for EUR 500.","subject":"newsletter/issue-42/sponsor","property":"booking","value":"Friday EUR 500","status":"proposal","actor":"editor@example.org","authority":"unknown","interval":"issue-42","condition":"unknown","owner":"editor","next":"check approval"},
 {"id":"reply","anchor":"B","digest":"D2","quote":"We accept the Friday slot for EUR 500.","subject":"newsletter/issue-42/sponsor","property":"booking","value":"Friday EUR 500","status":"acceptance-candidate","actor":"buyer@example.org","authority":"owner-confirmed purchasing mandate for this issue","interval":"issue-42","condition":"none stated","owner":"editor","next":"verify inventory before booking","basis":"A","basis_digest":"D1","terms":"I offer the Friday slot for EUR 500."}
]
```

Allowed status values are request, proposal, intent, acknowledgment, reaction, acceptance-candidate, commitment-candidate, amendment, rejection, cancellation, reported-action, draft, gap and conflict. Acceptance, commitment, amendment and cancellation candidates require distinct grounded terms and documented authority. Where a single message asserts an obligation without corroboration retain intent or reported-action and record the missing support. Review differences grouped by subject, property and interval. Separate genuine changes from contradictions. The validator checks references and structural prerequisites. The agent must judge meaning, authority and scope. Every result remains a report with adopted=false.

For a frozen capture run this from scripts with paths set by the trusted host. Keep validated outputs in a separate private directory.

```python
from messages import decode, digest, check
from evidence import assertions
data = decode((run / 'result.json').read_bytes())
check(digest(data) == (run / 'READY').read_text(), 'changed result')
by = {m['anchor']: m for m in data['messages'] if not m['disputed']}
records, review = assertions(by, claims)
```

For authorised cross-source reconciliation run python3 -B scripts/communications/compare.py RUN1/result.json RUN2/result.json with stdout directed to private storage. The output uses zero-based source positions. Compare exact internet IDs, content projections, addresses and disputed properties. Different HTML rendering, provider attachment IDs and missing fields can change projections. Keep every source pointer. For other Hoover outputs compare a term with its original document, session decision or workspace owner record. A copy of the same email adds no independent support.

In LeanOS discover the active worker contract before delivering. Pass only the allowed fields through the existing filesystem intake. Never create worker definitions, overwrite canonical facts or assume a future host feature. If no compatible contract exists, keep records as a standalone review queue and state the missing mapping. A newsletter sales worker may review the booking, an editor may check available inventory, and finance may reconcile an invoice against a payment record. No worker inherits permission to publish, invoice or contact a customer from this evidence.
