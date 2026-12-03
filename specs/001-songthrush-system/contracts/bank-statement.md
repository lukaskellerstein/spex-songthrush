# Bank statement file

UTF-8 (a byte order mark is accepted), `;` separated, this header exactly:

```text
date;amount;currency;variable_symbol;account_name;message
2026-09-03;7800.00;CZK;20260012;Novakova Jana;Songthrush Eliska
2026-09-04;5400.00;CZK;;Petr Dvorak;skola hudby
```

- `date` is `YYYY-MM-DD`; `amount` uses `.` and at most two decimals; `variable_symbol`,
  `account_name` and `message` may be empty.
- Any unreadable line refuses the whole file, naming the line. Nothing is stored.
- Zero or negative amounts are outgoing money and are ignored, with their count shown.
- A row is already known if as many identical rows are stored as the file holds up to that one.
- **Matched**: currency CZK, symbol equal to the number of an unpaid invoice without the dash, and
  amount equal to its amount due. Leading zeros in the symbol are ignored.
- Everything else goes to the sort-out list with a reason: no symbol, unknown symbol, already paid,
  wrong amount, wrong currency.
- The office resolves a row by assigning it to an invoice, recording a repayment, or dismissing it
  with a note. Assigning a smaller amount does not mark the invoice paid until the sum reaches the
  amount due; any surplus becomes family credit.
