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
| Code | 800 to 2,900 lines (measured) | 10,000 to 20,000 lines (our estimate) |
| Agent work | 6 to 39 minutes (measured) | several hours (our estimate) |

The whole build will not fit in the memory of one agent session. A tool must keep its plan and
its progress somewhere outside the session, or it loses track.

## The expected solution

The owners do not know which technology to use, and a good tool asks them. We expect a system
like this:

- **Web UI:** React with TypeScript. Three areas: the parents' portal in Czech and English, the
  teachers' portal, and the back office for the office and the director, in Czech.
- **API:** Python with FastAPI.
- **Database:** PostgreSQL, with migrations and backups.
- **Scheduled jobs:** payment reminders, same-day text messages, month close, and deleting old
  data.
- **No real outside services:** card payment, email and text messages each sit behind one
  interface, with a local fake. Emails and text messages are files in an outbox folder.
- **Import:** the weekly bank statement, as a CSV file.
- **Containers:** it runs in Docker, with Docker Compose on one computer, and it has the
  Kubernetes files to deploy it (deployments, services, an ingress, cron jobs, secrets and
  storage). Nothing is deployed.

```mermaid
flowchart LR
  PA[Parents<br/>Czech + English] --> W[Web UI<br/>React + TypeScript]
  TE[Teachers] --> W
  OF[Office and director] --> W
  W --> A[API<br/>Python + FastAPI]
  BANK[Bank statement CSV] --> A
  A --> DB[(PostgreSQL)]
  J[Scheduled jobs<br/>reminders, SMS, clean-up] --> DB
  A --> PAY[Card payment<br/>fake provider]
  A --> OUT[Email and SMS<br/>outbox]
```

### The parts

| Part | What it holds |
|:--|:--|
| Access | Accounts, the four roles, an easy sign-in for parents |
| School setup | Buildings, rooms, the school year, terms, holidays and breaks, prices |
| People | Families, students, teachers and their hours |
| Joining | Applications, trial lessons, offers, the waiting list, re-enrollment |
| Timetable | Weekly lesson times with no clashes, and every single lesson of a term |
| Attendance | Marks, notes, excuses, make-up lessons |
| Billing | Family invoices, discounts, part terms, money back, invoice numbers |
| Payments | Card, the bank statement import, matching, reminders, unpaid invoices |
| Instruments | The instruments, rentals, deposits and repairs |
| Teachers' pay | Rates, the month close, the export for the accountant |
| Messages | Email, text messages, the parents' choices, bulk email |
| Reports | The director's numbers |
| Personal data | Who sees what, photo consent, data export, deletion |
| Later: concerts | Concerts that book the hall and cancel the lessons that clash |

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

A good result shows it:

- One record for each single lesson, which attendance, make-up lessons, invoices, teachers' pay
  and reports all use.
- A rule holds across the parts. A lesson that the teacher cancels gives a right to a make-up
  lesson. With no make-up by the end of the term, it becomes money back on the next invoice,
  and it does not count for the teacher's pay. Tests check whole chains like this.
- The concerts fit in later without a rebuild: a concert is one more reason to cancel a lesson.

## How a test run works

1. Every tool starts from the tag `run-base`. It holds `IDEA.md`, a `CLAUDE.md` that says
   "commit your work when a part is done, do not push", and the worktree setup in `.claude/`.
   This README is not in that commit, so no tool reads it.
2. Each tool works in its own worktree and branch, with the same model and settings.
3. The first message names only the idea. A tool gets an owner decision only when it asks.
4. During the build, the owners change a few rules. This shows how a tool keeps its plan up to
   date when the work and the plan no longer match.
5. Code Judge scores each result from 0 to 100, with a checklist from the idea and the owners'
   decisions.

## Results

Not run yet. The results will go into `RESULTS.md`.
