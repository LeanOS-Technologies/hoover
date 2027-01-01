# Hoover

Hoover is an AI skill that turns scattered business records into a folder you can open, search and share selectively. It connects decisions to their sources, identifies outstanding commitments and shows where the evidence is missing.

For example, a newsletter publisher can find out who booked a sponsorship, what the publisher promised, whether the placement went live and whether the money arrived. Each question may have a different answer.

## Get started

Hoover is a skill you install in Claude or ChatGPT, in the browser or in the desktop app.

1. Download [Hoover.zip](https://github.com/LeanOS-Technologies/hoover/releases/latest/download/Hoover.zip) and add it as a skill.
2. Give your AI access to what you want examined, using the table below.
3. Name the business, the period and anything to leave out.

## Where to run it

| To examine | Use | Give access to |
| --- | --- | --- |
| **AI conversations** | Browser plugin | The Claude, ChatGPT or Grok account, open and signed in |
| **LinkedIn conversations** | Browser plugin | LinkedIn, open and signed in |
| **Workspaces** | Browser plugin | Notion or Confluence, open and signed in |
| **Public presence** | Browser plugin | Your website and public profiles |
| **Email** | Browser or desktop app | Your mailbox, connected to your AI |
| **Operations** | Browser plugin, or browser or desktop app with connected accounts | Your task, calendar and support tools, open and signed in or connected to your AI |
| **Files on your computer** | Desktop app | The folders you choose |
| **Finance and engineering** | Desktop app for files, browser plugin for online accounts | Statements, invoices and repositories, or the account open and signed in |

**Whenever a source opens in your browser, the browser plugin is the best tool.** Claude and ChatGPT both support one. It lets your AI read the pages you have open.

Start with one source and add others later.

## What to ask

**AI conversations**, with the browser plugin

> Hoover my Claude conversations about sponsor pricing. Separate my decisions from the assistant’s suggestions. List anything you couldn’t read.

**LinkedIn conversations**, with the browser plugin

> Hoover my LinkedIn conversations from this month about the newsletter. Show who is waiting for me, what each person needs and what we promised each other. Leave unread chats unopened.

**Email**, with the mailbox connected

> Hoover my work mailbox for the last six months. Show what each sponsor agreed to, what we still owe and by when. Exclude personal mail.

**Files**, in the desktop app

> Hoover the Newsletter and Company Records folders. Organise the agreements, invoices and published issues. Include copies of the originals and leave the source folders untouched.

**Public presence**, with the browser plugin

> Hoover our public presence, starting with our website. Show conflicting claims and broken links. Don’t submit any forms.

## What it answers

| Area | Questions |
| --- | --- |
| **AI conversations** | What was proposed, decided, changed or left unresolved? |
| **People** | Who am I talking to, what do they need, what is open and whose turn is it? |
| **Workspaces** | Which plans, policies and responsibilities are documented? |
| **Email** | Who agreed to what, on which terms and by when? |
| **Operations** | How does work actually happen? Where did it stall? |
| **Files** | Which documents belong together? Which version was signed? What is missing? |
| **Public presence** | What can a customer see? Where does it differ from your records? |
| **Finance** | What was billed, collected, earned or still owed? |
| **Engineering** | What is built, deployed and working? |

## What you receive

One private ZIP. Extract it and open `Start-Here.html`. Keep the folder together so its links work. The contents depend on your records. This example is for a fictional newsletter, Field Notes.

| File or folder | What to use it for |
| --- | --- |
| `Start-Here.html` | Read the overview offline and follow links to supporting records |
| `venture/field-notes/Start-Here.md` | Open the same business overview in a text editor |
| `People/` | See each relationship: the story, open questions and whose turn it is |
| `Findings.csv` | Filter everything found by subject and status, with its source and its copy in the folder, and see which files were not read |
| `Agreements/` and `Enquiries/` | Distinguish signed commitments from prospective deals |
| `Operations/Results.md` | Review completion, delays and unresolved work |
| `Operations/Follow-up.csv` | Filter open cases by owner or deadline in a spreadsheet |
| `Operations/Timeline.csv` | Trace an event back to its source |
| `Originals/` | Inspect approved copies of supporting documents |
| `Open-questions.md` and `Sources.md` | See what remains uncertain and what was examined |

From `People/` down, everything sits inside `venture/field-notes/`. Check `Sources.md` before drawing conclusions: a missing section can mean the source was not available.

## Privacy and limits

- Hoover reads only what you give your AI access to. Your AI provider processes it under your account’s terms.
- It does not send messages, make payments, publish or change your records.
- The ZIP can contain confidential documents and has no password. Review it before sharing.
- Some images, audio and video need extra tools in your AI. Ask what it could not examine.
- To update, supply the previous folder and the new records. For people, Hoover continues from the last message it read and keeps your corrections.
- LinkedIn restricts tools that read its pages. Hoover reads only the conversations you ask for, in your own browser. Whether to use it there is your decision.

## Technical notes

- The bundled tools need Python 3.11 or later on macOS, Linux or Windows with WSL. Without code execution, your AI follows the written methods and skips the calculations and archive checks.
- Hoover works without LeanOS. If you have LeanOS, unpack the ZIP into `venture/{your venture}/intake/{date}/` in your LeanOS folder and ask for `/run-workflow import-business`.
- Start reading at [`SKILL.md`](SKILL.md). The methods are in [`references/methods.md`](references/methods.md) and all 127 operations in [`references/commands.md`](references/commands.md).

## Licence

Free for personal use, your own business and client work. You may not resell it, offer it through a paid marketplace or service, or include it in a paid product. See the [licence](LICENSE).
