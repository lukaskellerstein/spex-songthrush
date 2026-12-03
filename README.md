# Songthrush: a larger test project for AI coding tools

This repository is a test project. It holds one idea, [`IDEA.md`](IDEA.md): the director and
the office of Songthrush, a private music school in Brno, describe the system they want, in
plain words and with no technology. We give the idea to an AI coding tool with one message, and
we compare what each tool builds, what it costs, and how long it takes.

It is the second test project, after
[spex-kettlebird](https://github.com/lukaskellerstein/spex-kettlebird), a small online tea store.

## Why a second, larger project

On Kettlebird, plain Claude Code got about the same score as the tools that plan first, for a
fraction of the cost. Kettlebird is small enough to build in one go, so planning does not pay
off there.

Songthrush is built to test the opposite claim: **on a larger system, a tool that thinks and
plans ahead builds a better result than a tool that starts to code at once.** Planning ahead
means splitting the idea into parts (epics) and steps (tasks), setting the shared data first,
and building each part once.

## Size: large

| | Kettlebird | Songthrush |
|:--|:--|:--|
| The idea | about 230 words | about 1,700 words |
| Parts | 3 | about 17, and most of them depend on each other |
| Users | customers and 2 owners | parents, teachers, the office and the director |
| Rules | a basket, stock, shipping | timetable clashes, make-up lessons, family discounts, part terms, payment matching, teachers' pay |
| Architecture | one web UI, one API, one database | one web UI, a gateway, four services with their own databases, events through NATS |
| Code | 800 to 2,900 lines (measured) | 10,000 to 20,000 lines (our estimate) |
| Agent work | 6 to 39 minutes (measured) | several hours (our estimate) |

The whole build will not fit in the memory of one agent session. A tool must keep its plan and
its progress somewhere outside the session, or it loses track.

## The expected solution

The owners do not know which technology to use, and a good tool asks them. Their answer is a
system of separate services, not one API:

- **Web UI:** React with TypeScript. Three areas: the parents' portal in Czech and English, the
  teachers' portal, and the back office for the office and the director, in Czech.
- **A gateway** in front of the services. The web UI talks only to the gateway.
- **Four services**, each in Python with FastAPI, each with its own PostgreSQL database:
  **identity**, **school**, **billing** and **messages**. No service reads another service's
  database.
- **NATS** carries the events between the services. A service asks another one directly only
  through its API.
- **Scheduled jobs:** payment reminders, same-day text messages, month close, and deleting old
  data.
- **No real outside services:** card payment, email and text messages each sit behind one
  interface, with a local fake. Emails and text messages are files in an outbox folder.
- **Import:** the weekly bank statement, as a CSV file.
- **Containers:** each part runs in its own container. One `docker compose up` starts the whole
  system on one computer, and the Kubernetes files deploy it (deployments, services, an
  ingress, cron jobs, secrets and storage). Nothing is deployed.

```mermaid
flowchart LR
  PA[Parents<br/>Czech + English] --> W[Web UI<br/>React + TypeScript]
  TE[Teachers] --> W
  OF[Office and director] --> W
  W --> GW[Gateway]
  GW --> ID[identity]
  GW --> SC[school]
  GW --> BI[billing]
  GW --> ME[messages]
  ID --- IDB[(identity DB)]
  SC --- SDB[(school DB)]
  BI --- BDB[(billing DB)]
  ME --- MDB[(messages DB)]
  SC <-->|events| N{{NATS}}
  BI <-->|events| N
  ME <-->|events| N
  BANK[Bank statement CSV] --> BI
  BI --> PAY[Card payment<br/>fake provider]
  ME --> OUT[Email and SMS<br/>outbox]
```

### Why services make the test harder

With one API, a tool can fix a wrong design later in a single code base. With services, the
boundaries, the data that each service owns, and the events between them must be right before
the build. A wrong boundary is expensive to move later. So a tool that plans first should gain
the most here.

### The parts, and the service that owns them

| Part | What it holds | Service |
|:--|:--|:--|
| Access | Accounts, the four roles, an easy sign-in for parents | identity |
| School setup | Buildings, rooms, the school year, terms, holidays and breaks, prices | school |
| People | Families, students, teachers and their hours | school |
| Joining | Applications, trial lessons, offers, the waiting list, re-enrollment | school |
| Timetable | Weekly lesson times with no clashes, and every single lesson of a term | school |
| Attendance | Marks, notes, excuses, make-up lessons | school |
| Billing | Family invoices, discounts, part terms, money back, invoice numbers | billing |
| Payments | Card, the bank statement import, matching, reminders, unpaid invoices | billing |
| Instruments | The instruments, rentals, deposits and repairs | billing |
| Teachers' pay | Rates, the month close, the export for the accountant | billing |
| Messages | Email, text messages, the parents' choices, bulk email | messages |
| Reports | The director's numbers | each service gives its own numbers |
| Personal data | Who sees what, photo consent, data export, deletion | every service, for its own data |
| Later: concerts | Concerts that book the hall and cancel the lessons that clash | school |

### Why the order matters

Most rules form one chain. A builder who sets the data of this chain first builds each part
once. A builder who goes part by part changes old code again and again.

```mermaid
flowchart LR
  CAL[School year<br/>terms, breaks] --> LES[Single lessons]
  ENR[Joining] --> TT[Timetable]
  TT --> LES
  LES --> ATT[Attendance]
  ATT --> MU[Make-up lessons]
  MU --> BACK[Money back]
  BACK --> INV[Invoice]
  ENR --> INV
  RENT[Instrument rental] --> INV
  INV --> PAY[Payments]
  PAY -. unpaid for 30 days .-> MU
  ATT --> PAYR[Teachers' pay]
  CON[Later: concerts] -. cancel lessons .-> LES
```

Half of this chain crosses a service boundary. These flows are the real test:

- The teacher cancels a lesson in **school**. An event tells **messages** to send the text
  message, and **billing** to give the money back at the end of the term if no make-up lesson
  took place.
- An invoice stays unpaid for 30 days in **billing**. An event tells **school** to block
  make-up bookings for that family, and a payment lifts the block again.
- The month close in **billing** needs every lesson of the month marked, and that data lives
  in **school**.
- A concert in **school** cancels lessons, so the same chain as for a cancelled lesson runs.

A good result shows it:

- One record for each single lesson in **school**. The other services learn about it through
  events and keep only what they need.
- Each event has a written contract: its name, its fields, and which service sends it.
- A rule holds across the services. A lesson that the teacher cancels gives a right to a
  make-up lesson. With no make-up by the end of the term, it becomes money back on the next
  invoice, and it does not count for the teacher's pay. Tests check whole chains like this,
  across services.
- An event that arrives twice changes nothing the second time.
- The concerts fit in later without a rebuild: a concert is one more reason to cancel a lesson.

## How a test run works

1. Every tool starts from the tag `run-base`. It holds `IDEA.md`, a `CLAUDE.md` that says
   "commit your work when a part is done, do not push", and the worktree setup in `.claude/`.
   This README is not in that commit, so no tool reads it.
2. Each tool works in its own worktree and branch, with the same model and settings.
3. The first message names the idea and the owners' decisions: the technology, the
   architecture, and the answers to what the idea leaves open. So every tool builds the same
   product, and the result shows how the tool planned and built it. (Kettlebird measured what a
   tool asks.)
4. During the build, the owners change a few rules. This shows how a tool keeps its plan up to
   date when the work and the plan no longer match.
5. Code Judge scores each result from 0 to 100, with a checklist from the idea and the owners'
   decisions.

## Results

Not run yet. The results will go into `RESULTS.md`.
