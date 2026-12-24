# Kelvin support inbox

[Try the demo](https://kelvin-support-inbox.random-planzz.workers.dev/) · [Open the playground](https://kelvin-support-inbox.random-planzz.workers.dev/playground)

[Filter test report](FILTERS.md) · [Rule dictionary](rules.json) · [Automated checks](sorter.test.js)

Run `node run.js` with Node.js 20 or later, then `node --test`. No installation, credentials or server required. Tests regenerate the output. On Node 22.23.5 all 5 tests passed, including 50 input shuffles.

## Why this exists

Kelvin’s three-person team handles about 1,800 emails per week. A morning export cannot confirm live technician location, refunds or sender identity. A reply also cannot cancel a visit. This prototype puts time-sensitive messages first and prepares only reviewable visit updates. It makes no network calls and requires no API key, database or framework.

## Quick start

Download the repository ZIP from GitHub and extract it, or clone the private repository with an authorized account.

```sh
git clone https://github.com/element-bendr/kelvin-support-inbox.git
cd kelvin-support-inbox
node run.js
node --test
```

Open the HTML files from the extracted folder. GitHub’s file view shows the source. Regeneration replaces the three outputs listed below. No build step is needed to view the committed copies.

| Path | Purpose |
|---|---|
| [data/client-inbox.json](data/client-inbox.json) | Invented request, 24 messages and 13 tickets |
| [rules.json](rules.json) | Editable phrases and language hints |
| [sorter.js](sorter.js) | Shared classification, masking, ordering and draft logic |
| [run.js](run.js) | Generates the pages and JSON |
| [playground.js](playground.js), [style.css](style.css) | Browser controls and presentation |
| [docs/index.html](docs/index.html) | Review queue, reasons and draft checks |
| [docs/playground.html](docs/playground.html) | Isolated example queue with editable filters |
| [docs/results.json](docs/results.json) | Ordered decisions, matches, reasons and nullable drafts |

## Review workflow

Start with the burning smell in m11, the three same-day messages on SR-40112, the repeated leak in m03 and the conduct complaint in m20. A closed record does not resolve a new complaint. Check that the cancellation in m13 reaches dispatch.

Expand each message to inspect the winning rule, trigger words and any additional matches. Verify sender ownership outside this tool and refresh the ticket before using a draft. The checkboxes are temporary reminders. Follow up separately on unassigned visits and parts delays.

## How matching works

The sorter compares subject and body with case-insensitive literal phrases. The lowest matching pile number wins. Capitalization, greetings, punctuation emphasis and “urgent” alone confer no priority. Sales language with a ticket or order goes to review unless a higher priority applies. Unrecognized mail goes to pile 5.

Ticket references accept spaces, hyphens or no separator. The full number must match. The received date in each message defines today. A past visit, closed ticket or unsupported status on a visit question requires review. Missing matches remain in visit status for lookup. A future scheduled ticket supplies its absolute date and slot. The export supplies the timestamp. Language hints select English or Hinglish templates.

Receipt time and ID break ties. Same-day groups use the first receipt. Visit questions sort by date, ticket and receipt time, with undated questions last by receipt time.

## Experiment safely

Type only invented text in the playground, optionally choose a ticket, and inspect position, pile and trigger words. Edit comma-separated phrases to re-sort examples. Safety words are locked. Reset discards edits. To change the shared rules permanently, edit the JSON file and run both commands again.

The renderer escapes email text and masks common phone and Aadhaar-style numbers while keeping ticket and order references readable. The source fixture retains its invented numbers. Never substitute real customer data or publish customer records.

Open [the review page](docs/index.html) directly. Expand a message to see its evidence and any draft. Check ownership and the live ticket before using a draft. Nothing is sent or saved by the page. [The playground](docs/playground.html) uses separate invented examples. Both pages work offline. [Sorted JSON](docs/results.json) includes the recorded matches.

## Proposed order

The client still needs to approve this order.

1. Safety comes first because a missed hazard matters more than a false alarm.
2. Same-day visits have a short window for intervention. Groups follow their first message.
3. Serious complaints need escalation.
4. Cancellations and changes require action before a visit.
5. Unclear or conflicting messages need a person before routine work.
6. Visit questions can often use the snapshot. Earlier dates come first, then ticket and receipt time. Undated messages follow in receipt order.
7. Refunds, documents and installation need separate processes. A refund status question counts as a refund.
8. Vendors and sales can wait.

## Scope and limits

All sample data is invented. The 24 messages produced seven scheduled drafts and two follow-up drafts. Two further visit questions need exact ticket lookups. A higher-priority message in piles 1–4 suppresses all drafts on that ticket.

The inbox is dated Friday 11 December 2026 despite the Thursday description. The open export includes closed tickets. Its 07:00 snapshot cannot establish current arrival times or sender identity. Confirm which Monday the client means.

The rules in `rules.json` were shaped by 24 emails and will miss new phrasing. Literal matches can raise false alarms, especially figurative safety language. Mixed requests and language detection need human review. Number masking covers common formats only. Treat the source and derived files as private.

Work stops at local review and experimentation. No live mailbox, stored approvals, model calls or dispatch. Compare with staff decisions on more anonymized mail before considering integration.

## Cloudflare demo

The public demo has eight invented messages, one per priority, and a separate playground. Expand the visit status message to review a draft. In the playground, try “My heater is sparking” and then “Please reschedule my visit”. All sorting runs in the browser. Use invented text only.

To rebuild and deploy from a signed-in Cloudflare environment with Wrangler available, run the following in a POSIX shell.

```sh
demo_dir=$(node run.js --demo) && npx wrangler deploy --assets "$demo_dir"
```

The demo build writes only two HTML files in a fresh temporary directory. Never deploy the repository or the local review folder. The 24-message acceptance report covers the offline dataset.

## One thing I'd change

I would test the filter against a few weeks of anonymised historical emails before adding more rules.

The current version gets all 24 examples right, but I designed the rules with those examples in front of me. That makes them a useful acceptance test, not a reliable measure of how well the filter handles unfamiliar emails.

I'd run it alongside the support team and compare its decisions with theirs. I'd pay particular attention to missed safety issues, incorrectly prioritised complaints, and drafts that a reviewer considers misleading.

Those disagreements would tell me what to improve first and whether introducing an AI model would actually help.

## How I used AI

I used ChatGPT and Codex to analyse the requirements, discuss implementation choices, generate code, build the review dashboard and playground, write tests, and prepare documentation.

I used AI to explore edge cases such as incomplete ticket numbers, conflicting priorities, sensitive information, and situations where a reply should be withheld.

I also used it to run the automated tests and verify the browser interface.

The application itself does not use AI. Classification is rule-based, replies are generated from templates, and all processing happens locally. This keeps the behaviour predictable, explainable, and easy to audit.

The most important distinction for me was between using AI to help build the software and deciding whether the client's problem justified putting AI into the software.
