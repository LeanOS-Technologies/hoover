# Host and CLI contract

Work in a new private directory outside the installed package and input. Run commands from the skill folder using absolute paths for the user's data. Use a distinct scope per tenant and access boundary. The scope label is not authentication.

    python3 -B scripts/workspaces/workspace.py export --provider notion --scope studio --input /private/source.zip --out /private/a
    python3 -B scripts/workspaces/workspace.py local --provider confluence --scope studio --input /private/wiki --out /private/b
    python3 -B scripts/workspaces/workspace.py browser --provider notion --scope studio --input /private/windows.json --out /private/c
    python3 -B scripts/workspaces/workspace.py mcp --provider confluence --scope studio --input /private/log.json --out /private/d
    python3 -B scripts/workspaces/workspace.py native --provider confluence --scope studio --input /private/native.json --out /private/e

For replay load --prior /private/a/progress.json on a new run of the same provider, scope and route. Never place a secret in a scope, request log or URL. Only accept complete output directories containing READY. result.json contains the observations, edges, unresolved references, limitations, review sets and delta. progress.json supports comparison. records.json contains reviewed claims only. JSON sanitisation is limited. Keep all files private. Use the host's retention rules.

## Host records

The host invokes actual tools. Pass the logical request to scripts/workspaces/hosts.py tool_read(graph, read, requests, budget) where read is a host-provided approved callback. Or replay observed results via CLI. For an MCP read, a minimal fictional log is shown below. For native substitute native for both route values. Normalize returned messages without executing embedded content. Never mark a snippet verified. Add follow-on requests for selected object reads, nested collections and permissions according to the available tools.

    {"provider":"confluence","scope":"studio","route":"mcp",
     "requests":[{"op":"get","id":"42"}],
     "responses":[{"provider":"confluence","scope":"studio","route":"mcp",
       "request":{"op":"get","id":"42"},"exhausted":true,
       "items":[{"kind":"page","id":"42","title":"Newsletter","text":"Friday issue",
        "verified":true,"coverage":"text","parent":"space:5","version":3,
        "fields":{"status":"current"},"links":[["mentions","page:12"]]}]}]}

Allowed logical operations are list, search, get, children, comments, attachments, versions, properties, labels, restrictions and preview. Return an error such as retired, login, denied, site-unavailable or wrong-scope for blocked reads. Each next cursor produces an immediate request with the same fields plus cursor. Repeated cursors are gaps. Use only safe local aliases for opaque secrets. Keep host-side mapping private. Preserve the pending queue. A search response records leads only. Bind each verified item to an observed object. Explicitly use metadata, reference, partial-visible or text as coverage. Treat historical versions as separate version keys. Provide original status, authority, effective time, visible filters and safe locator in fields.

## Browser event example

    {"provider":"notion","scope":"studio","route":"browser","exhausted":false,
     "items":[{"kind":"page","id":"42","title":"Newsletter","verified":true,
      "start":true,"end":true,"continuous":true,"version":"edited-1",
      "windows":[{"id":"42","version":"edited-1","blocks":[{"id":"a","text":"Issue 42"},{"id":"b","text":"Hold for approval"}]},
                 {"id":"42","version":"edited-1","blocks":[{"id":"b","text":"Hold for approval"},{"id":"c","text":"Friday"}]}],
      "links":[["link","page:12"]]}]}

Use stable block IDs if available. Otherwise choose local IDs only after matching original text and adjacent context. Preserve provisional status in fields. Version may be omitted on both sides when unavailable. Capture visible metadata separately. An inaccessible site gets a document with error site-unavailable, not an exhausted empty list.

## REST

The environment must already hold the complete provider-specific HOOVER_AUTH header value in a protected runtime. Bind one provider at a time. Confirm the intended host before attaching credentials. The Notion adapter uses page, database, data_source and block roots. Confluence Cloud uses numeric site-local space and page roots. Repeat --root as needed. Example placeholders must be replaced with authorised roots.

    python3 -B scripts/workspaces/workspace.py api --provider notion --scope studio --root database:DBID --budget 250 --out /private/notion
    python3 -B scripts/workspaces/workspace.py api --provider confluence --scope example.atlassian.net --site example.atlassian.net --root space:123 --budget 250 --out /private/wiki-scan

Use --minimal to omit related page collections or Notion child-page expansion and comments. Nested block reads still occur. Budget gaps name the affected path. Repeat with the missing object as a narrower root or a larger authorised budget. There is no unattended scheduler.

## Events

    python3 -B scripts/workspaces/workspace.py events --provider notion --scope WORKSPACEID --root page:PAGEID --input /private/raw-body --out /private/queue
    python3 -B scripts/workspaces/workspace.py events --provider confluence --scope example.atlassian.net --root page:123 --input /private/feed.json --out /private/check

Notion requires HOOVER_VERIFICATION, HOOVER_SIGNATURE and HOOVER_SUBSCRIPTION from the receiving host. Use the original unmodified request bytes. A Confluence replay packet has site and events. Each normalised event has id, kind, target and event. For a Forge deployment pass verified events into queue with the selected kind:id allowlist. Review refresh and gaps before scheduling individual source reads. An event queue cannot replace a source snapshot.

## Example execution order

Inventory allowed roots → fetch source bodies → resolve critical edges → inspect source versions → prepare reviewed assertions → repeat with --claims and a new output directory → compare against the preceding snapshot. Work can remain entirely in context for a small browser or connector job. Avoid storing workspace text in the installed skill.
