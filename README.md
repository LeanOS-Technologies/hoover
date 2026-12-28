# Hoover

Hoover is an AI skill that turns scattered business records into a folder you can open, search and share selectively. It connects decisions to their sources, identifies outstanding commitments and shows where the evidence is missing.

For example, a newsletter publisher can find out who booked a sponsorship, what the publisher promised, whether the placement went live and whether the money arrived. Each question may have a different answer.

## Get started

1. Install [Hoover.zip](https://github.com/LeanOS-Technologies/hoover/releases/latest/download/Hoover.zip) using your AI agent’s skill installer. If it accepts unpacked skills, extract the archive and select the `hoover` folder containing `SKILL.md`. Keep the scripts and references together.
2. Give the agent a starting point. Choose a business folder, upload an export, open an authorised browser tab or connect a relevant account.
3. Describe the business, time period and any exclusions. You can start with a single source and add others later.

> Hoover my newsletter business for the last six months. Start with the folder I selected. Use the connected work mailbox for sponsor correspondence and check the public newsletter archive for delivery. Exclude personal mail. Give me a private ZIP with the business records, outstanding commitments and anything you couldn’t verify.

When the ZIP is ready, extract it and open `Start-Here.html`. Keep the extracted folder together so the links to original files continue to work.

## What Hoover can examine

| Area | Sources | Questions Hoover can answer |
| --- | --- | --- |
| **Files** | Selected computer folders, uploads, company documents, spreadsheets, images, audio and video | Which documents belong together? Which version was signed? What is missing? |
| **Sessions** | Accessible ChatGPT, Claude and Grok conversations or exports | What was proposed, decided, changed or left unresolved? |
| **Workspaces** | Notion and Confluence pages, databases, comments and attachments | Which plans, policies and responsibilities are documented? |
| **Communications** | Gmail, Outlook and mail exports | Who agreed to what, on which terms and by when? |
| **Operations** | Tasks, calendars, support histories, delivery records and automation logs | How does work actually happen? Where did it stall? |
| **Presence** | Public websites, social profiles, directories, search results, reviews and published issues | What can a customer see? Where do public promises differ from internal records? |
| **Finance** | Agreements, invoices, statements, processor reports and accounting records | What was billed, collected, earned or still owed? |
| **Engineering** | Repositories, service configurations, deployment records and run histories | What is built, deployed and demonstrably working? |

Hoover selects the areas relevant to your request. An absent section can mean that no relevant source was available or that the area was outside the review. Check the coverage notes before drawing conclusions.

## Choose how to run it

### On your computer

Use an agent with permission to read the selected directories. Hoover can inspect files across several approved folders without moving the originals. Installing the skill alone does not grant access to your laptop.

> Hoover the Newsletter and Company Records folders on my computer. Organise the signed agreements, invoices, published issues and artwork. Include approved copies of the originals. Leave the source folders untouched.

### In a browser

Use a browser-enabled agent to read authorised tabs. For previous AI conversations, access depends on what the agent can open in the current account. An export can fill gaps when the agent cannot read its own history.

> Hoover the conversations about sponsor pricing in my open Claude account. Separate my decisions from the assistant’s suggestions. Tell me which conversations or attachments you couldn’t read.

### Through plugins and connectors

Use the services already connected to your agent. Hoover can combine information from different sources within the scope you specify. Each account retains its own permissions.

> Compare the sponsorship terms in my work Gmail with the Notion editorial calendar and the public issue archive. Show which placements were promised, which were published and which still need evidence.

### Public presence only

You can start with a public website even when no private records are available.

> Hoover our public presence, starting with our website. Check the pricing page, signup journey, social profiles and directory listings. Show conflicting claims and broken links. Stop before submitting any forms.

## What you receive

The default for a full reconstruction is one private business ZIP when the host can create files. The contents depend on the evidence. The Field Notes newsletter example includes the following files.

| File or folder | What to use it for |
| --- | --- |
| `Start-Here.html` | Read the overview offline and follow links to supporting records |
| `venture/field-notes/Start-Here.md` | Open the same business overview in a text editor |
| `Agreements/` and `Enquiries/` | Distinguish signed commitments from prospective deals |
| `Operations/Results.md` | Review completion, delays and unresolved work |
| `Operations/Follow-up.csv` | Filter open cases by owner or deadline in a spreadsheet |
| `Operations/Timeline.csv` | Trace an event back to its source |
| `Originals/` | Inspect approved copies of supporting documents |
| `Open-questions.md` and `Sources.md` | See what remains uncertain and what was examined |

The last six rows are relative to the business folder. The example uses fictional records. Its six-month review found 24 confirmed editions out of 26. A sender reported an $800 transfer, but the available records did not establish settlement. The payment remained open for verification.

## Privacy and limitations

- Specify which accounts and folders are in scope and whether originals may be copied. Review the ZIP before sharing it. The archive can contain confidential documents and is not password-protected by default.
- Hoover works within the host’s access and processing environment. A browser-based session does not guarantee local-only processing.
- For images, audio and video, check whether the agent examined the content, captions or metadata. Some formats require additional host tools.
- Hoover does not send messages, make payments, publish content or change source records. A reconstructed commitment gives the agent no authority to act on it.
- If the host cannot create a ZIP, Hoover can provide readable documents or an in-chat handover. For an update, supply the previous folder and the new evidence. Ask for a fresh snapshot and a summary of changes.

## LeanOS compatibility

Hoover works independently of LeanOS. It places business records under `venture/<business>/`. Where an existing LeanOS installation supplies approved destinations and input requirements, the agent can prepare documents for those destinations. The receiving installation controls acceptance. The private LeanOS kernel and worker packages are excluded from the skill.

## Inside the skill

The package contains 127 executable operations across business reconstruction, operations, presence, finance and engineering. Three source-specific readers have their own directories. File collection and the other analytical tools live in the shared core.

| Location inside `hoover/` | Purpose |
| --- | --- |
| [`SKILL.md`](SKILL.md) | Entry point for the agent |
| [`references/methods.md`](references/methods.md) and [`references/commands.md`](references/commands.md) | Business methods and executable operation map |
| [`references/run.md`](references/run.md) | Instructions for running the tools and checking results |
| `scripts/sessions/`, `scripts/workspaces/`, `scripts/communications/` | Source-specific acquisition and review |
| `scripts/core/sources.py`, `media.py`, `estate.py` | Local file collection, media handling and organisation |
| `scripts/core/operations.py`, `presence.py`, `finance.py`, `engineering.py` | Domain analysis |
| `scripts/business.py` and `scripts/publish.py` | Readable business documents, linked overview and ZIP verification |

The full offline execution path uses Python 3.11 or later on a POSIX system or Windows with WSL. Browser and plugin access comes from the host agent. A host without code execution can follow the written methods, but cannot run the bundled calculations or archive checks.

## Licence

Free for personal use and inside your own business. You may not sell it, repackage it for sale, offer it as a service or include it in a paid product. See the [licence](LICENSE).
