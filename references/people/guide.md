# People and conversations

Give the owner an understandable account of each relationship: who the person is, what was discussed, what is open and whose turn it is. LinkedIn is read in the browser. Email with the same person joins the same page. Hoover reads. The owner writes to people.

## Read LinkedIn

1. Take period and subject from the request. Confirm the signed-in account from the visible profile. Keep the owner's own profile address.
2. Look at how Messages opens before going further. If it opens the newest conversation by itself and that one is unread, tell the owner before continuing.
3. Walk the message list to the start of the period. Record name, date, visible preview and unread mark for each conversation.
4. Open conversations that match the subject. Leave out ads, recruiters and personal chats. List unclear ones by name for the owner to choose. List unread ones without opening them.
5. Read each selected conversation from its first message in scope to its last, scrolling with one or two repeated messages between screens. Record author, day, clock time, full text and attachment names. Turn "Today" or "Friday" into a date using the visible day separators. Leave a date out when it is not shown.
6. Take name, role and company from the conversation header. Open a profile only when these are missing, because the person may see the visit. Use the profile address as shown.
7. If LinkedIn shows a login, a warning or a limit, stop there. Deliver what was read.

Scroll and open conversations only. Never type in the message box, react, accept, connect or follow. Read at the pace of a person, within the conversations the owner asked for.

## Join a person across channels

| Evidence | Result |
| --- | --- |
| Same profile address or email address | Same person |
| The person gives their other address in a conversation | Same person, basis given |
| The profile shows the other address | Same person, basis profile |
| The owner says so | Same person, basis owner |
| Same name and company only | Two pages, shown as possibly the same |
| Same name only | Two pages |

## Open items and turn

| Opens | Waits for | Closes |
| --- | --- | --- |
| Question | The other side | An answer to that question |
| Promise | Whoever made it | A message showing or saying it was done, or its withdrawal |
| Objection | The other side | The same person says it is resolved |

A later message that does not address an item leaves it open. Thanks closes nothing. In a group conversation use only what was said between the owner and that person. Use ended only when the person declined or ended it. Silence is a number of days, never a no. When the end of a conversation was not read, the turn is unknown.

## Facts and reading

What someone wrote is a fact and is quoted with its date. "Asked for the price" is a fact. "Interested" is a reading and goes under reading with the message behind it. A suggested next step is a reading.

## Build the pages

Save the reading as an input file for the correspondence reader. List windows oldest first. Omit id when LinkedIn shows none. Leave count out unless it is known.

```json
{"binding":["linkedin","demo","browser"],"exhausted":false,"threads":[{"verified":true,"id":"conversation-1","title":"Jane Doe","participants":[{"name":"Sam Roe","profile":"https://www.linkedin.com/in/owner"},{"name":"Jane Doe","profile":"https://www.linkedin.com/in/jane-doe"}],"start":true,"end":true,"continuous":true,"windows":[{"thread":"conversation-1","messages":[{"author":"https://www.linkedin.com/in/jane-doe","date":"2026-12-05","time":"14:20","body":"Does it work with our documents?","attachments":[]}]}]}]}
```

```sh
python3 -B scripts/communications/mail.py browser --provider linkedin --scope demo --input /private/in/linkedin.json --out /private/linkedin
```

Read email with the correspondence guide into its own folder. Then write the notes. Take each anchor from result.json and copy each quote exactly.

```json
{"owner":["linkedin:owner","owner@example.org"],
 "people":[{"name":"Jane Doe","keys":["linkedin:jane-doe","jane@birch.example"],"role":"Operations director","company":"Birch Labs",
  "joins":[{"keys":["linkedin:jane-doe","jane@birch.example"],"basis":"given","anchor":"A1","quote":"My email is jane@birch.example"}],
  "reason":{"text":"Preparing client proposals","anchor":"A0","quote":"we help teams prepare client proposals"},
  "need":{"text":"Faster proposals","anchor":"A2","quote":"We lose two days on every proposal."},
  "story":[{"anchor":"A2","quote":"We lose two days on every proposal."}],
  "items":[{"kind":"question","anchor":"A3","quote":"Does it work with our documents?"},
           {"kind":"question","anchor":"A3","quote":"What does it cost?","closed":{"anchor":"A4","quote":"It costs 99 USD."}}],
  "reading":[{"text":"Proposal time looks like the main need","anchor":"A2","quote":"We lose two days on every proposal."}],
  "next":"Answer the documents question"}],
 "themes":[{"text":"Works with existing documents","anchors":["A3"]}],
 "not_read":[{"channel":"LinkedIn","name":"Ann Poe","state":"unread"}]}
```

People may also have offer, with the owner's words, and ended, with theirs. States for not_read are unread, unclear and left-out.

```sh
python3 -B scripts/business.py --business demo --people /private/notes.json --conversations /private/linkedin --conversations /private/mail --out /private/output/People.zip
```

Add --folder or --plan to include people in a wider business folder. A refused quote, join or closing means the notes and the messages disagree. Return to the message and correct the notes.

Without code execution write the same documents directly: Start-Here.md, People/Overview.md, one page per person, People/People.csv and People/Conversations-read.md. Use the headings Now, Open, What this is about, Story, Hoover’s reading, Your corrections, Contact, Same person because and Read up to.

## Continue from last time

Ask for the previous folder or ZIP if it is not supplied. It is the only memory between runs.

1. Read each person's page. "Read up to" quotes the last message read in each conversation. "Your corrections" outranks any earlier reading.
2. In each conversation with new messages, scroll back to the quoted message and capture from it onwards. Set start to false. If the message cannot be found, read the whole conversation.
3. In the notes include only people with something new. Close earlier items under closes: `{"open":"exact quote of the open item","anchor":"A9","quote":"Yes, it reads your documents."}`.
4. Add --previous with the earlier folder or ZIP. Everyone else, and everything not replaced, is carried over.

The overview then opens with what changed. The new folder holds the people pages and anything built in the same run. Keep the earlier folder for its other documents.
