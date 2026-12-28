# Reconstruction from first principles

A workspace is a set of observations acquired under a specific access boundary at a cutoff. It contains claims about a business. An operational fact requires separate justification.

    Source = (provider, tenant, boundary, route, cutoff)
    Object = (kind, stable ID, observed version, fields, body, coverage)
    Edge = (origin, relation, destination)
    Evidence = (source, object, passage, digest, speaker, observation time)
    Assertion = (entity, property, value, unit, interval, disposition, evidence)
    Work = (question, intended outcome, owner, inputs, evidence, limits, next check)

## Identity and ownership

Keep definitions distinct from instances and presentations. A database defines properties, each row is a page, a filtered view selects rows. A Confluence space contains objects. A page may cite another page or display a macro. An embedded preview of an agreement is a rendering. It cannot prove signature or payment. Retain source type and locator even after a business identity match.

Join an entity first by authoritative key, then by corroborated attributes and compatible time. For example, contract number plus issuer and effective period may bind an invoice to an agreement. Similar titles only nominate matches. Never combine tenants implicitly. Group equivalent evidence without multiplying the evidential weight of copies. Preserve conflicting observations under the same ID. A renamed page retains its ID. A missing page on repeat can reflect permissions, filtering, omitted input or deletion. Require an independent deletion witness.

## Professional method

1. Identify the operational question, decision owner, permitted audience and cost of a wrong conclusion. Make the smallest sufficient source inventory. Separate titles, retrieved bodies, previewed files and verified original bytes.
2. Form a typed graph of containment, citation, relation, dependency, assignment, version, comment, attachment and observed ordering. Treat containment cycles as errors. A reference cycle is legal. Missing edges remain open. Check pagination, collapsed content, attachment counts, version drift and redactions before claiming completeness.
3. Extract assertions from exact passages. Record speaker versus quoted author, source authority, effective period, units and exclusions. Label an inferred workflow separately from a documented process or observed event. A template implies intended work. Repeated related events support an inferred process. Test it against a counterexample and an alternative ordering.
4. Reconcile per property. Compare a contract against an approved amendment and the actual transaction separately. Resolve competing values only when their meanings, authority and interval match. A comment can correct a draft without amending an agreement. Do not treat a newer timestamp as sufficient authority. Use independent corroboration for consequential events.
5. Identify missing evidence by obligation. A required property with no authorised observation is unknown. A value outside the permitted interval is stale. A contradicted property needs a decider. A blocked collection needs access. Record owner, specific input, location searched, affected action, independent work and resume condition.
6. Construct the current business view by entity, decision and workflow. Distinguish current, proposed, reported, rejected, superseded and disputed. Expose material evidence and unresolved work. Never promote automatically.

## Machine handoff

Pass --claims with a reviewed JSON array on a fresh acquisition of the same input. Each row requires the following strings.

    {"id":"r1","key":"page:42","digest":"COPY_FROM_NODE","quote":"Hold for approval",
     "subject":"issue-42","property":"release","value":"waiting for approval",
     "status":"reported","authority":"editorial note","interval":"unknown",
     "owner":"editor","next":"Confirm approval for this exact issue"}

Allowed statuses are reported, proposed, decision-candidate, obligation-candidate, rejected, conflict, gap and superseded. The reader checks passage inclusion, source digest, variant conflicts and row identity. It cannot certify professional interpretation, owner authority or factual truth. Different values generate review groups. They may be compatible. Keep gaps with no passage in the separate gap register.

For LeanOS pass records as reports only. Bind to a consumer's actual input contract using its public filesystem boundary. A candidate requires separate acceptance. NeedData names input, responsible owner and resumption condition. Conflict identifies incompatible claims and decider. Failure names the failed read and recovery route. Preserve independent work when one route is blocked. Never register workers, mutate venture state, start billing, send messages or release a deliverable during reconstruction.

## Newsletter example

A Notion database lists a $2,000 rate. A scoped Confluence agreement records $1,600 for issue 42. A comment reports an $800 transfer. These are three properties. No payment receipt was read. Finance can verify the transfer and prepare a conditional $800 balance. The editor can continue preparing the issue. A missing sponsor approval blocks the affected release decision. The Sales handoff contains terms and evidence limits. The Finance handoff requests settlement proof. The Editorial handoff specifies slot and approval requirements. Each receives only necessary fields.
