# Clickable totals in the matrix

In the matrix an underlined total opens the banking statements on a click.
Every other total is grey and not underlined. Two rules decide that, and
the second is subject to the first.

This file gives both rules, what was wrong before 28 November 2026 and
what was changed, and why the 1000–2999 totals are the same in the `sdog`
and `hd_sdog` columns of a balance country (`dbo.country.has_balance = 1`,
e.g. `beheer_sdog`).

---

## 1. The two rules

### Visibility rule: is a drill-through allowed

The visibility rule says whether a login may open a person's statements at
all. It is described in `documentation/scoping.md` and was not changed.

| Login | May open that person's statements when |
| --- | --- |
| `personal`, `unit` | always |
| `local` (center) | `dbo.person.visibility` is true |
| `country` | `dbo.center.visibility` is true and `dbo.person.visibility` is true |

| Where | What it does |
| --- | --- |
| `require_statement_details` in `client/app/centrale_sync.py` | The control. Refuses a statement request the login may not make. |
| `_apply_country_center_visibility` in `client/app/centrale_sync.py` | Blanks the category totals for a country login when the center is not visible. |
| `visibilityAllowsDrillThrough` in `client/frontend/src/App.tsx` | The same rule on screen, from `people[].visibility` and `center_visibility` on the matrix payload. |

### Clickability rule: is this total clickable

`cellOpensStatements` in `client/frontend/src/App.tsx` is true when all
three hold:

1. the visibility rule allows the drill-through;
2. the row is not the saldo or datum footer;
3. the person is listed in `matrix.used[category]`, so there are
   statements to open.

The cell then gets the class `clickable` and the click handler. Otherwise
it gets `empty-cell` and no handler.

| Visibility rule | Statements for that person on that category | Total |
| --- | --- | --- |
| allows | yes | black, underlined, opens the statements |
| allows | no | grey, not underlined, no click |
| refuses | yes or no | grey, not underlined, no click |

A country login on a center whose `dbo.center.visibility` is off does not
get the amounts at all. The table then carries `country-opaque`.

Underlined means clickable, for every login. A `personal` or `unit` login
now sees its clickable totals underlined too, whatever
`dbo.person.visibility` says.

### Why so few cells are clickable on a balance country

`matrix.used` is built by `build_matrix` in `hub/app/matrix.py`
(lines 380–389 and 432–479).

| Category | A person column is in `used` when |
| --- | --- |
| Bank-linked post (`category_map` gives an account) | that person has a booking row on the mapped account in that year |
| Spaar mirror post with `dbo.transaction_mirror` rows | the person is in the center that owns the pair |
| Every other code, 3000–4999 included | that person has a booking row on that code |
| A post that is only an opening balance or only `dbo.journal` rows | never |

The amounts are wider than that. Lines 419–431 write the country figure of
every 1000–2999 post into every person column (section 3), and
`load_center_year_matrix` in `hub/app/sql_replica.py` (lines 905–913) adds
the journal and mirror effect on 3000–4999 to every person as well. So a
balance country shows many amounts with no statements behind them for that
person. Those totals are grey.

A `local`, `personal` or `unit` login hides the rows where nobody has
statements (`omitEmpty`), so the grey totals are mostly a country-login
sight.

---

## 2. What was wrong and what was changed

Before the change the underline followed the visibility rule alone. The
class `visibility-open` was put on every cell of a person whose statements
may be opened, with or without statements behind the amount. Its CSS rule
also set the colour, and it was more specific than the grey of
`empty-cell`. So nearly every total was black and underlined, and only a
few of them opened anything.

The visibility rule itself was not touched. Only the styling moved from
“this person may be opened” to “this cell opens”.

| File | Change |
| --- | --- |
| `client/frontend/src/index.css` | The two `visibility-open` rules and the `country-person-opaque` rule are gone. New rule `.totals-table td.num.clickable { text-decoration: underline; }`. |
| `client/frontend/src/App.tsx` | `visibilityAllowsDrillThrough` holds the visibility rule under its own name; `cellOpensStatements` calls it first. `MatrixTable` and `PersonColumnTable` no longer set `visibility-open`, `country-person-opaque` or `country-visible`. |
| `client/frontend/src/types.ts` | Two comments no longer say that visibility underlines. |
| `documentation/scoping.md` | The country paragraph says which amounts are underlined. |

The hub and the client BFF were not changed. `matrix.used` was already
correct, and the BFF already refused what the visibility rule refuses.

### Styling notes

The grey comes from the rule that was already there,
`.totals-table td.empty-cell`. It is no longer overridden.

The new rule sets no colour, and the specificity of `empty-cell` was not
raised. The selected row (`.totals-table tr.active td`) has to keep
winning, otherwise the text on the blue row is black or grey instead of
white.

The `country-opaque` rule stays.

Saldo and datum are never clickable. Only a country login sees those rows,
and there they were already grey and not underlined. To make them black,
add:

```css
.totals-table tr.banksaldo-row td.empty-cell {
  color: inherit;
}
```

### Build

Run `npm run build` in `client/frontend`. The client process serves the new
`dist`; a browser refresh picks it up.

---

## 3. Why `sdog` and `hd_sdog` show the same 1000–2999 totals

The matrix has one column per person. A balance-sheet post has no person.
`build_matrix` therefore does not split the post over the columns: it
repeats the one country figure in every column.

1. `load_center_year_matrix` first fills each person's cells with that
   person's own booking sums, for all codes.
2. `build_matrix` then asks `present_balance_cents(country, year)` in
   `shared/shared/balance_values.py` for the present value of every
   1000–2999 post. The arguments are the country and the year. There is no
   person, center or account in the call. This is the same function the
   balance app uses for the sheet (`balance_category_breakdown`), which is
   why the sheet has each post once.
3. Lines 419–431 of `hub/app/matrix.py` overwrite the cells of step 1 with
   that figure, for every person in the matrix:

```python
for pack in packs:
    ...
    for code, name in balance_names.items():
        cents = balance_cents.get(code)
        ...
        cells[name][family] = f"{cents / 100:.2f}"
```

`sdog` and `hd_sdog` are two persons of the same center, so they get the
same number. The only exception in that loop is a spaar mirror post, which
is set to 0.00 for persons of a center that does not own the pair. Two
persons of one center are never told apart.

None of the parts of the figure is kept per person:

| Post | Figure |
| --- | --- |
| Bank-linked | live `dbo.account.balance` of the mapped account, plus `dbo.journal` |
| Every other A/P post | `dbo.balance_opening` for that year, plus `dbo.transaction_mirror`, plus `dbo.journal`, plus the booking rows on that code of every person in the country |
| `equity`, `profit` | not overlaid; calculated on the sheet only |

What follows from that:

- The row is not a sum over the columns. Each column already holds the
  whole post. Adding `sdog` and `hd_sdog` counts it twice.
- The figure does not follow the selected bank or account. That is on
  purpose, see the comment at lines 332–334 of `hub/app/matrix.py`.
- The sign is the sheet sign (activa `−X`, passiva `+X`), not the
  statement sign of the 3000–4999 rows.
- The click is still per person (section 1). The same number can be
  clickable in one column and grey in the other. The bank post of the HD
  account shows the same balance under both persons, and opens only for
  the person who has rows on that account. These repeated figures are a
  large part of the grey totals.

A person-scoped login never sees this: `scope_matrix` in
`client/app/centrale_sync.py` drops the 1000–2999 rows for that login.
