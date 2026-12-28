# Installation and verification

Upload the ZIP containing the single hoover-workspaces folder in a compatible skill manager. Where a host discovers local Agent Skills, install the folder in that host's recognised skills location. Keep SKILL.md and its relative resources together. Tool access depends on the host. No background service, subscription, connector, OAuth grant or vendor account is installed.

Run from the skill folder with Python 3.10 or later.

    python3 -B -m unittest discover -s scripts

The tests use fictional content, simulated provider replies and temporary local files. They cover graph identity and version conflicts, containment cycles, delta refresh, reviewed evidence, read-only host bindings, pagination, browser gaps, permission failures, nested Notion reads, Confluence page resources, ZIP handling, XML entity subsets, change events and output isolation.

For a live check, request one authorised root. Verify the account, read its heading, follow one relevant internal link, validate an exact passage against the source, return to the starting page, then repeat the input through the adapter. Expect stable identities, no duplicate blocks, source-specific edge types and an empty change set on identical input. Confirm absent access produces an explicit limitation. Treat empty results as bounded to the returned collection. Record any portions not tested. Never seed a production workspace merely to validate this skill.
