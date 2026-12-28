# Host integration

Probe operations on each run. Availability varies by application surface, subscription, permissions and policy. Resolve current tool names using host discovery. Never invent a tool. A skill supplies procedure, not permissions. Record capabilities separately for search, enumeration, fetch, selected-tab reading, browser navigation, parsing, private file delivery and continuation.

## ChatGPT

- For visible current conversation, capture only the available turns. For prior chat discovery, use native history search or the available personal-context retrieval interface under its own instructions. A contextual summary, identifier breadcrumb or memory is a lead. Do not cite it as an inspected message.
- For browser use on the web, a user can mention @Chrome or select a tab through the attachment menu. In a read-only chat surface use exposed tab-reading tools only. When navigation needs a Work handoff, follow the host's handoff rule. In an action-capable session use the host's browser controls and respect site permissions. Different browser surfaces can have separate sessions.
- A supplied private chat URL may be valid even when the current agent cannot open it. Check the selected tab, signed-in workspace, project and visible title. When allowed, use the application's history search for a unique phrase or title, then verify the actual thread. Archived items may appear in search. Do not unlock a protected thread yourself. Never use public web search for a private title or URL.
- If a referenced file matters, resolve the exact authorised current file using the available file connector. Keep the historical statement distinct from later revisions. If the original is inaccessible, record a reference only.

## Claude

- Native chat search is scoped. Search outside projects separately from a specific project when the user authorised both and the host exposes both. Search results are retrieval evidence, not necessarily full conversations.
- Claude in Chrome can run in the Chrome side panel or through supported Cowork or Claude Code surfaces. A Cowork-backed side panel supports installed skills. Older or restricted surfaces may not. Use the agent's actual browser interface, visible tab and site permissions. Do not assume a Claude.ai chat can drive a Chrome tab.
- If the host cannot access its own page, use available native search, a selected transcript or an authorised export. Transferring one provider's content to another is a separate disclosure. Require the user to choose that scope before transferring anything.
- For a Claude installation use a single folder named hoover-sessions containing SKILL.md, references and scripts. The host's skill upload expects a ZIP containing this folder. The optional agents/openai.yaml is ChatGPT display metadata only.

## Other agents

Use the same operation contract. Prefer explicit data input if no conversation interface is exposed. Never treat a URL as bearer authority. Do not substitute a consumer chat archive with records from a developer API account.

## Official references

- [OpenAI skills](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)
- [OpenAI browser surfaces](https://help.openai.com/en/articles/20001277-using-the-built-in-browser-in-the-chatgpt-desktop-app)
- [OpenAI chat search](https://help.openai.com/en/articles/10056348-finding-your-chats-projects-and-files-in-chatgpt)
- [OpenAI export](https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data)
- [Claude custom skills](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills)
- [Claude search boundaries](https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context)
- [Claude in Chrome](https://support.claude.com/en/articles/12012173-get-started-with-claude-in-chrome)
- [Claude export](https://support.claude.com/en/articles/9450526-export-your-claude-data)

## Provider bindings and installation

- ChatGPT — Plugins → Skills → Add → Upload from your computer where enabled. For native discovery use the available past-chat retrieval operation. Treat personal-context summaries as leads. For connected browser work use the ChatGPT browser extension when existing profile access is required. Probe tab reading and navigation independently. Consumer history is separate from API conversations.
- Claude.ai — Upload the ZIP via Skills where custom skills are enabled. Use chat search where available. Determine the actual project coverage from the returned scope. For browser control invoke Claude in Chrome through a supported host such as Cowork or Claude Code. Check whether the current surface exposes both the skill and the extension. An enabled chat search does not establish browser control.
- Grok Build — Extract the hoover-sessions folder under ~/.grok/skills/ or the project's .grok/skills/ and invoke /hoover-sessions in a supported terminal. For grok.com check for a real prior-chat search or permitted browser tool. Otherwise use an authorised export. Grok on X, Grok Build local sessions, API histories and grok.com are separate sources. No assumption of ZIP upload in consumer Grok or automatic access to its private chats.
- If a plugin offers only public web search, generic filesystem access or model inference, leave the private-history operation unbound. For a plugin with full transcripts first compare one known message, speaker and thread against a trusted sample. Record discrepancies, limits and missing content. Prefer existing read-only operations. Never install a connector or enable new permissions on the user's behalf during a walk.

[Claude skills](https://support.claude.com/en/articles/12512180-use-skills-in-claude) · [Grok Build discovery](https://docs.grok.com/build/features/skills-plugins-marketplaces) · [Grok account FAQ](https://x.ai/legal/faq) · [ChatGPT export JSON](https://help.openai.com/en/articles/9106926-transfer-exported-conversations-between-chatgpt-accounts)
