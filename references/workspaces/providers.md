# Provider semantics

## Notion

A workspace contains pages and databases. A database is a container. Enumerate its data sources individually, retrieve each schema and query its rows. Bind database, data source and page IDs separately. A visible database view carries filters, sorting and grouping. Keep a view observation with these conditions. A view's rows cannot establish the entire database. Search is restricted to objects exposed to the integration and is not an exhaustive content search.

For each page capture title, parent, lifecycle, last edit and typed property values. Keep internal property IDs through renames. Distinguish absent, unavailable, null, zero, false and empty lists. Preserve dates with original zone, numeric units, option IDs, formulas and rollup outputs. Paginate long property values. A formula result is an observation under that schema. An incomplete rollup cannot justify a total. A relation references another page. Do not fetch its destination outside the permitted roots. An unshared target may make a valid relation look empty.

Walk blocks in order. Retrieve nested children recursively. A child page has its own boundary. Preserve tables, headers, checkboxes, linked pages, mentions, files and synced sources. Deduplicate shared sources by ID, keeping all observed placement edges. Retain links to inaccessible sources. Treat comments as attributed discussion. A resolved thread, a deletion and a missing permission can have identical visible symptoms.

REST conventions used by the adapter are Notion-Version 2026-12-01, /v1/databases, /v1/data_sources, /v1/pages, /v1/blocks and /v1/comments. The query endpoint uses POST for reading rows. Follow has_more and next_cursor, including short non-final pages. Inspect query limits and incomplete status. For large collections commission bounded partitions separately and reconcile stable IDs. Do not reconstruct missing rollups by guessing. Avoid storing expiring file URLs. Read actual bytes only with separate authority.

## Confluence Cloud

A site contains spaces and typed content. Confirm site and immutable space ID before listing current pages. Preserve parent type, parent ID, position, version number, status, page subtype and labels. Do not collapse pages into a tree by title. Folders, live docs, databases, whiteboards, blog posts, templates and custom content may require distinct host operations. Record unsupported classes explicitly. The bundled REST scan covers pages and selected page-related collections. Other classes can enter as verified host records. Do not silently count an unsupported class as zero.

Distinguish storage XHTML, Atlassian Document Format, rendered text and exported HTML. Keep macro names and link targets. A macro placeholder does not prove its expanded result. Use approved UI reads of the rendered result when needed. Track dates and applied filters for embedded reports. Inline comments have a selection context, footer comments a document context. Prefer stable thread IDs and exact quoted anchors. The initial page comment list may omit replies. Inspect separately when exposed. Version metadata does not establish historic body contents.

Read Confluence Cloud v2 under /wiki/api/v2. Follow the next Link or _links.next cursor only at the trusted original endpoint with its original filters. REST 403, ambiguous 404, throttling or missing permission evidence constrain only the observed scope. Keep effective permissions unknown unless checked independently. Never derive readership from the operator's ability to view a page.

## Documentation used

- [Notion versioning](https://developers.notion.com/reference/versioning), [database](https://developers.notion.com/reference/retrieve-a-database), [query](https://developers.notion.com/reference/query-a-data-source), [children](https://developers.notion.com/reference/get-block-children), [properties](https://developers.notion.com/reference/retrieve-a-page-property), [comments](https://developers.notion.com/reference/list-comments), [rate limits](https://developers.notion.com/reference/request-limits)
- [Notion exports](https://www.notion.com/help/export-your-content), [MCP](https://developers.notion.com/guides/mcp/get-started-with-mcp), [webhooks](https://developers.notion.com/reference/webhooks), [delivery](https://developers.notion.com/reference/webhooks-events-delivery)
- [Confluence Cloud v2](https://developer.atlassian.com/cloud/confluence/rest/v2/intro/), [pages](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-page/), [comments](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-comment/), [attachments](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-attachment/), [versions](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-version/)
- [Confluence exports](https://support.atlassian.com/confluence-cloud/docs/export-content-to-word-pdf-html-and-xml/), [Atlassian MCP migration](https://support.atlassian.com/atlassian-ai-gateway/docs/how-to-upgrade-from-atlassian-mcp-v1-to-atlassian-mcp-v2/), [Forge events](https://developer.atlassian.com/platform/forge/events-reference/confluence/)
