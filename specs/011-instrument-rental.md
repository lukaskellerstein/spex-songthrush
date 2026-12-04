# 011 Instrument rental

Epic: st-v05

## Why
The school rents its own instruments and must know where each one is.

## What
- About 40 instruments (violins in four sizes, cellos, flutes, guitars), each with its own number.
- A student rents one for a term. The office records rental, return and condition. An instrument in repair cannot be rented.
- Rent is 900 CZK for a term, also when it starts mid-term. A deposit of 2 000 CZK is paid once and paid back when the instrument returns in good condition.

## Not this
- The invoice lines for rent and deposit: 012.

## Acceptance
- A1 The office keeps instruments with unique number, kind, size and condition.
- A2 A rented or in-repair instrument cannot be rented.
- A3 The office records rental for a term and return with condition.
- A4 Rent of 900 CZK per term and one deposit of 2 000 CZK are passed to billing; a rental kept on has no second deposit.
- A5 After a return in good condition the office can record the deposit as paid back.
- A6 The sample data command also makes about 40 instruments.

## Your words
> IDEA.md lines 132-140

## Decisions
- D1 2026-12-04 Rent is the full 900 CZK even if it starts mid-term. (my pick, ok)
- D2 2026-12-04 The deposit is a separate invoice line; the office returns it by bank and records that. (my pick, ok)
- D3 2026-12-04 A rental kept into the next term is renewed without a second deposit. (my pick, added while writing; not on the screen you approved)
- D4 2026-12-04 Sample data also gets instruments. (my pick, ok)
- D5 2026-12-04 (build, st-v05) now: billing keeps its own copies of families, terms, prices, places, teachers and lessons from events; rent and deposit are rows in billing's charges table waiting for an invoice · was: "passed to billing" · why: instruments live in billing
- D6 2026-12-04 (build, st-v05) now: a kept-on rental is a new rental row for the next term; a return records good or damaged, and the deposit pay-back is recorded only after a good return · was: not said · why: simplest

## Changes
