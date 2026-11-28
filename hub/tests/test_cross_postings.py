"""Cross-postings: registered-account transfers with a same-day counterpart."""
from __future__ import annotations

import unittest
from contextlib import ExitStack
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from app import cross_postings
from app.cross_postings import (
    GROUP_LOCAL,
    NEVER_LOCALS,
    CategoryLink,
    CpRule,
    PairLegs,
    _IBAN_NL46,
    _IBAN_NL84,
    _load_candidates,
    _pair_locals,
    apply_cross_postings,
    assoc_pair_local_codes,
    between_registered_accounts,
    category_id_for_local_code,
    category_id_offset,
    group_accounts,
    group_booking_ids,
    is_country_bank_role,
    managed_category_ids,
    matching_transaction_ids,
    pair_local_codes,
    stored_category_id,
    user_digits,
    _sheet_pair_opposed,
)

# Country 5 rows: cp 1200, siasib 1100, sia 1126, sib 1125.
_LEGS = PairLegs(cp=1200, siasib=1100, sia=1126, sib=1125)

# The rows hub/sql/cp_rules.sql inserts.
_RULES = (
    CpRule("geldautomaat", 1, "hd", None, False, None, None, "role", "cash", "booking", None),
    CpRule("unit-hd", 1, "unit", "hd", True, "category_id", "assoc_cat_id", "role", "rc", "other", "booking.category_id"),
    CpRule("source-unit", 1, "unit", "source", True, "assoc_cat_id", "category_id", "other.assoc_cat_id", None, None, None),
    CpRule("source-unit", 2, "source", "unit", True, "category_id", "assoc_cat_id", "role", "rc", "other", "other.assoc_cat_id"),
    CpRule("source-source", 1, "source", "source", False, None, None, "role", "siasib", "booking", "other.category_id"),
)


class CrossPostingMatchTests(unittest.TestCase):
    def test_opposite_amounts_on_two_accounts_match(self) -> None:
        day = date(2026, 3, 1)
        matched = matching_transaction_ids(
            [
                (1, 10, day, Decimal("-12.50"), 20),
                (2, 20, day, Decimal("12.50"), 10),
                (3, 10, day, Decimal("-4.00"), 20),
            ]
        )
        self.assertEqual(matched, {1, 2})

    def test_same_account_does_not_match(self) -> None:
        day = date(2026, 3, 1)
        matched = matching_transaction_ids(
            [
                (1, 10, day, Decimal("-8"), 10),
                (2, 10, day, Decimal("8"), 10),
            ]
        )
        self.assertEqual(matched, set())

    def test_extra_same_amount_on_that_day_stays_out(self) -> None:
        day = date(2026, 3, 1)
        matched = matching_transaction_ids(
            [
                (1, 10, day, Decimal("-100"), 20),
                (2, 20, day, Decimal("100"), 10),
                (3, 30, day, Decimal("100"), 10),
            ]
        )
        self.assertEqual(matched, {1, 2})

    def test_one_day_apart_matches(self) -> None:
        matched = matching_transaction_ids(
            [
                (1, 10, date(2026, 3, 1), Decimal("-8"), 20),
                (2, 20, date(2026, 3, 2), Decimal("8"), 10),
            ]
        )
        self.assertEqual(matched, {1, 2})

    def test_same_day_wins_over_the_neighbouring_day(self) -> None:
        day = date(2026, 3, 1)
        matched = matching_transaction_ids(
            [
                (1, 10, day, Decimal("-8"), 20),
                (2, 20, day, Decimal("8"), 10),
                (3, 20, day + timedelta(days=1), Decimal("8"), 10),
            ]
        )
        self.assertEqual(matched, {1, 2})

    def test_two_days_apart_does_not_match(self) -> None:
        matched = matching_transaction_ids(
            [
                (1, 10, date(2026, 3, 1), Decimal("-8"), 20),
                (2, 20, date(2026, 3, 3), Decimal("8"), 10),
            ]
        )
        self.assertEqual(matched, set())

    def test_receipt_without_a_return_iban_is_not_a_pair(self) -> None:
        day = date(2026, 9, 8)
        matched = matching_transaction_ids(
            [
                (1, 10, day, Decimal("-2700"), 20),
                (2, 20, day, Decimal("2700"), None),
            ]
        )
        self.assertEqual(matched, set())

    def test_both_bookings_must_name_each_other_and_oppose(self) -> None:
        day = date(2026, 9, 8)
        matched = matching_transaction_ids(
            [
                (1, 10, day, Decimal("-2700"), 20),
                (2, 20, day, Decimal("2700"), 10),
            ]
        )
        self.assertEqual(matched, {1, 2})

    def test_opposite_amount_on_a_different_account_is_not_the_counterpart(self) -> None:
        day = date(2026, 9, 2)
        matched = matching_transaction_ids(
            [
                (1, 10, day, Decimal("-2400"), 20),
                (2, 30, day, Decimal("2400"), 10),
            ]
        )
        self.assertEqual(matched, set())

    def test_payment_without_a_receipt_that_day_is_rejected(self) -> None:
        matched = matching_transaction_ids(
            [
                (1, 10, date(2026, 9, 2), Decimal("-2400"), 20),
            ]
        )
        self.assertEqual(matched, set())

    def test_only_registered_counterparty_ibans_enter_the_list(self) -> None:
        day = date(2026, 9, 8)
        accounts = {
            "NL97INGB0114425876": [20],
            "NL11INGB0006729488": [30],
        }
        kept = between_registered_accounts(
            [
                (1, 10, day, Decimal("-2700"), "NL97 INGB 0114 4258 76"),
                (2, 10, day, Decimal("-50"), "NL00INGB0000000000"),
                (3, 10, day, Decimal("500"), "nl11ingb0006729488"),
            ],
            accounts,
        )
        self.assertEqual([row[0] for row in kept], [1, 3])
        self.assertEqual(kept[0][4], 20)
        self.assertEqual(kept[1][4], 30)

    def test_sib_to_sia_is_the_cp_row_and_the_siasib_row(self) -> None:
        self.assertEqual(pair_local_codes(_IBAN_NL46, _IBAN_NL84, legs=_LEGS), (1200, 1100))
        self.assertEqual(pair_local_codes(_IBAN_NL84, _IBAN_NL46, legs=_LEGS), (1100, 1200))
        self.assertEqual(
            category_id_for_local_code(1200),
            11200,
        )
        self.assertEqual(category_id_for_local_code(1100), 11100)
        # No cp / siasib rows: both legs stay uncategorized.
        self.assertEqual(pair_local_codes(_IBAN_NL46, _IBAN_NL84), (None, None))

    def test_missing_link_columns_run_no_rule(self) -> None:
        self.assertEqual(
            _pair_locals(
                None,
                60,
                39,
                "sia",
                "sib",
                1200,
                _IBAN_NL84,
                _IBAN_NL46,
                "source",
                "source",
                _LEGS,
            ),
            (None, None),
        )

    def test_unresolved_assoc_does_not_run_the_old_rules(self) -> None:
        self.assertEqual(
            _pair_locals(
                [],
                60,
                39,
                "sia",
                "sib",
                1200,
                _IBAN_NL84,
                _IBAN_NL46,
                "source",
                "source",
                _LEGS,
            ),
            (None, None),
        )

    def test_sib_to_a_sib_unit_is_the_unit_code_and_the_sib_row(self) -> None:
        self.assertEqual(
            pair_local_codes(
                _IBAN_NL46, "NL61INGB0002843544", "sib", "sib", "", "unit1108",
                legs=_LEGS,
            ),
            (1108, 1125),
        )
        self.assertEqual(category_id_for_local_code(1108), 11108)
        self.assertEqual(category_id_for_local_code(1125), 11125)
        self.assertEqual(
            pair_local_codes(
                "NL61INGB0002843544", _IBAN_NL46, "sib", "sib", "unit1108", "",
                legs=_LEGS,
            ),
            (1125, 1108),
        )
        self.assertEqual(
            pair_local_codes(
                _IBAN_NL46, "NL61INGB0002843544", "sib", "sia", "", "unit1108",
                legs=_LEGS,
            ),
            (None, None),
        )
        # No sib row in dim_category: the unit leg is left uncategorized.
        self.assertEqual(
            pair_local_codes(_IBAN_NL46, "NL61INGB0002843544", "sib", "sib", "", "unit1108"),
            (1108, None),
        )

    def test_sia_to_a_sia_unit_is_the_unit_code_and_the_sia_row(self) -> None:
        self.assertEqual(
            pair_local_codes(
                _IBAN_NL84, "NL61INGB0002843544", "sia", "sia", "", "unit1108",
                legs=_LEGS,
            ),
            (1108, 1126),
        )
        self.assertEqual(category_id_for_local_code(1126), 11126)
        self.assertEqual(
            pair_local_codes(
                "NL61INGB0002843544", _IBAN_NL84, "sia", "sia", "unit1108", "",
                legs=_LEGS,
            ),
            (1126, 1108),
        )

    def test_unit_xx0x_and_hd_sibling_split_1xx1x_and_the_cp_row(self) -> None:
        self.assertEqual(
            pair_local_codes(
                "NL00INGB0000000001",
                "NL00INGB0000000002",
                "sib",
                "sib",
                "unit1108",
                "hd",
                legs=_LEGS,
            ),
            (1118, 1200),
        )
        self.assertEqual(
            pair_local_codes(
                "NL00INGB0000000002",
                "NL00INGB0000000001",
                "sia",
                "sia",
                "hd",
                "unit1102",
                legs=_LEGS,
            ),
            (1200, 1112),
        )
        self.assertEqual(category_id_for_local_code(1118), 11118)
        self.assertEqual(category_id_for_local_code(1112), 11112)
        self.assertEqual(category_id_for_local_code(1200), 11200)
        self.assertTrue(
            _sheet_pair_opposed(1118, Decimal("-100"), 1200, Decimal("100"))
        )
        self.assertTrue(
            _sheet_pair_opposed(1100, Decimal("100"), 1200, Decimal("-100"))
        )
        self.assertTrue(
            _sheet_pair_opposed(1108, Decimal("-100"), 1126, Decimal("100"))
        )
        self.assertTrue(
            _sheet_pair_opposed(1108, Decimal("-100"), 1125, Decimal("100"))
        )
        self.assertEqual(
            pair_local_codes(
                "NL00INGB0000000001",
                "NL00INGB0000000002",
                "sib",
                "sia",
                "unit1108",
                "hd",
                legs=_LEGS,
            ),
            (None, None),
        )
        self.assertEqual(
            pair_local_codes(
                "NL00INGB0000000001",
                "NL00INGB0000000002",
                "sib",
                "sib",
                "unit1025",
                "hd",
                legs=_LEGS,
            ),
            (None, None),
        )

    def test_assoc_writes_cp_on_the_hd_booking(self) -> None:
        links = (
            CategoryLink(1053, 1053, "hd", 44, 1056),
            CategoryLink(1056, 1056, "unit", 21, 1051),
            CategoryLink(1051, 1051, "source", 18, 1101),
            CategoryLink(1101, 1101, "rc", 21, 1051),
            CategoryLink(1111, 1111, "rc", 44, 1056),
            CategoryLink(11020, 1020, "source", 39, 11125),
            CategoryLink(11025, 1025, "unit", 40, 11020),
            CategoryLink(11104, 1104, "rc", 40, 11020),
            CategoryLink(11125, 1125, "sib", 39, 11020),
            CategoryLink(11010, 1010, "source", 60, 11126),
            CategoryLink(11100, 1100, "siasib", 60, 11020),
            CategoryLink(11126, 1126, "sia", 60, 11010),
        )
        keizersgracht = links + (CategoryLink(1110, 1110, "cp"),)
        instudo = links + (CategoryLink(11200, 1200, "cp"),)
        self.assertIsNone(
            assoc_pair_local_codes(instudo, 40, 39, "den eker", "sib", 1200)
        )
        self.assertEqual(
            assoc_pair_local_codes(keizersgracht, 21, 44, "keizersgracht", "keizersgracht", 1110, _RULES),
            (1111, 1110),
        )
        self.assertEqual(
            assoc_pair_local_codes(keizersgracht, 44, 21, "keizersgracht", "keizersgracht", 1110, _RULES),
            (1110, 1111),
        )
        self.assertIsNone(
            assoc_pair_local_codes(links, 21, 18, "keizersgracht", "algemeen", 1110, _RULES)
        )
        self.assertEqual(
            _pair_locals(
                links,
                21,
                18,
                "keizersgracht",
                "algemeen",
                1110,
                "",
                "",
                "",
                "",
                _LEGS,
                _RULES,
            ),
            (None, None),
        )
        self.assertEqual(
            assoc_pair_local_codes(links, 21, 18, "keizersgracht", "keizersgracht", 1110, _RULES),
            (1101, 1101),
        )
        self.assertEqual(
            assoc_pair_local_codes(links, 18, 21, "keizersgracht", "keizersgracht", 1110, _RULES),
            (1101, 1101),
        )
        sdog = tuple(
            CategoryLink(1101, 1101, "rc", None, 1051) if link.category_id == 1101 else link
            for link in links
        ) + (CategoryLink(1110, 1110, "cp"),)
        self.assertEqual(
            assoc_pair_local_codes(sdog, 21, 18, "keizersgracht", "keizersgracht", 1110, _RULES),
            (1101, 1110),
        )
        self.assertEqual(
            assoc_pair_local_codes(sdog, 18, 21, "keizersgracht", "keizersgracht", 1110, _RULES),
            (1110, 1101),
        )
        self.assertIsNone(
            assoc_pair_local_codes(instudo, 40, 39, "den eker", "sib", 1200, _RULES)
        )
        self.assertEqual(
            assoc_pair_local_codes(instudo, 40, 39, "den eker", "den eker", 1200, _RULES),
            (1125, 1104),
        )
        self.assertEqual(
            assoc_pair_local_codes(instudo, 39, 40, "den eker", "den eker", 1200, _RULES),
            (1104, 1125),
        )
        self.assertEqual(
            assoc_pair_local_codes(instudo, 60, 39, "sia", "sib", 1200, _RULES),
            (1100, 1200),
        )
        self.assertEqual(
            assoc_pair_local_codes(instudo, 39, 60, "sib", "sia", 1200, _RULES),
            (1200, 1100),
        )

    def test_everything_else_stays_uncategorized(self) -> None:
        self.assertEqual(
            pair_local_codes("NL11INGB0006729488", "NL61INGB0002843544", legs=_LEGS),
            (None, None),
        )
        self.assertEqual(pair_local_codes(_IBAN_NL84, _IBAN_NL84, legs=_LEGS), (None, None))

    def test_country_banks_are_roles_starting_with_unit_source_or_funds(self) -> None:
        self.assertTrue(is_country_bank_role("unit1108"))
        self.assertTrue(is_country_bank_role("user1108"))
        self.assertTrue(is_country_bank_role("source"))
        self.assertTrue(is_country_bank_role("funds"))
        self.assertFalse(is_country_bank_role("bank"))
        self.assertFalse(is_country_bank_role("mirror"))
        self.assertEqual(user_digits("unit1108"), 1108)

    def test_pair_legs_codes_skip_missing_rows(self) -> None:
        self.assertEqual(_LEGS.codes(), {1100, 1125, 1126, 1200})
        self.assertEqual(PairLegs(cp=1200).codes(), {1200})
        self.assertEqual(PairLegs().codes(), set())

    def test_country_5_stores_local_code_plus_10000(self) -> None:
        self.assertEqual(pair_local_codes(_IBAN_NL46, _IBAN_NL84, legs=_LEGS), (1200, 1100))
        self.assertEqual(category_id_for_local_code(1100), 11100)
        self.assertEqual(category_id_for_local_code(1108), 11108)
        self.assertEqual(category_id_for_local_code(1200), 11200)
        self.assertEqual(category_id_for_local_code(1200, country_id=4), 1200)
        balance = [4, 5, 6]
        self.assertEqual(category_id_offset(4, balance), 0)
        self.assertEqual(category_id_offset(5, balance), 10000)
        self.assertEqual(category_id_offset(6, balance), 20000)
        self.assertEqual(category_id_for_local_code(1100, 6, balance), 21100)
        self.assertEqual(category_id_for_local_code(1200, 6, balance), 21200)
        # Country 7 takes the next block only when it has a balance.
        # A gap (no balance on 6) does not consume 20000.
        self.assertEqual(category_id_for_local_code(1100, 7, [4, 5, 7]), 21100)
        self.assertEqual(category_id_for_local_code(1100, 7, [4, 5, 6, 7]), 31100)

    def test_a_live_bank_category_is_not_released(self) -> None:
        found = managed_category_ids(
            {
                1100: 11100,
                1125: 11125,
                1126: 11126,
                1200: 11200,
                1021: 11021,
            },
            {1108, 1021},
            {11021},
            role_codes=_LEGS.codes(),
        )
        self.assertIn(11100, found)
        self.assertIn(11125, found)
        self.assertIn(11126, found)
        self.assertIn(11200, found)
        self.assertIn(11108, found)
        self.assertNotIn(11021, found)
        # Without role rows only the digit codes are managed.
        self.assertEqual(managed_category_ids({}, {1108}), {1108, 11108})

    def test_dim_category_row_supplies_the_stored_id(self) -> None:
        self.assertEqual(stored_category_id(1100, {1100: 11100}), 11100)
        self.assertEqual(stored_category_id(1100, {}), 11100)


# SDOG as it is stored: the five banks all point at 1110 Kruisposten.
_SDOG_IBAN = {18: "NL18", 44: "NL44", 21: "NL21", 17: "NL17", 19: "NL19", 70: "NL70"}
_SDOG_LINKS = (
    CategoryLink(1051, 1051, "source", 18, 1110),
    CategoryLink(1053, 1053, "hd", 44, 1110),
    CategoryLink(1054, 1054, "bank", 17, 1110),
    CategoryLink(1055, 1055, "bank", 19, 1110),
    CategoryLink(1056, 1056, "unit", 21, 1110),
    CategoryLink(1057, 1057, "cash", 44, None),
    CategoryLink(1110, 1110, "cp"),
    # A bank outside the group. source-unit writes its centrale leg to 1101.
    CategoryLink(1060, 1060, "unit", 70, 1051),
    CategoryLink(1101, 1101, "rc", 70, 1051),
    CategoryLink(1111, 1111, "rc", 44, 1056),
)


class GroupRuleTests(unittest.TestCase):
    def test_sdog_is_the_only_country_with_the_exception(self) -> None:
        self.assertEqual(GROUP_LOCAL, {4: 1110})
        self.assertEqual(NEVER_LOCALS, {4: frozenset({1101, 1111})})

    def test_the_group_is_read_from_assoc_cat_id(self) -> None:
        self.assertEqual(group_accounts(_SDOG_LINKS, 1110), {17, 18, 19, 21, 44})
        self.assertEqual(group_accounts(_SDOG_LINKS, None), set())
        self.assertEqual(group_accounts(None, 1110), set())
        # A bank that points elsewhere leaves the group.
        moved = tuple(
            CategoryLink(1055, 1055, "bank", 19, 1051) if link.category_id == 1055 else link
            for link in _SDOG_LINKS
        )
        self.assertEqual(group_accounts(moved, 1110), {17, 18, 21, 44})

    def test_a_group_booking_names_another_group_bank(self) -> None:
        group = {17, 18, 19, 21, 44}
        rows = [
            (1, 18, "nl44"),  # group to group
            (2, 21, "NL 44"),  # spaces and case are ignored
            (3, 18, "NL70"),  # the other bank is outside the group
            (4, 70, "NL18"),  # the booking is outside the group
            (5, 18, "NL18"),  # its own IBAN
            (6, 18, ""),  # no counterparty IBAN
            (7, None, "NL44"),
        ]
        self.assertEqual(group_booking_ids(rows, group, _SDOG_IBAN), {1, 2})
        self.assertEqual(group_booking_ids(rows, {18}, _SDOG_IBAN), set())
        self.assertEqual(group_booking_ids(rows, set(), _SDOG_IBAN), set())


class _RunCursor:
    """Answers the three lookups ``apply_cross_postings`` runs itself."""

    def __init__(self) -> None:
        self._rows: list = []

    def execute(self, sql: str, params: object = ()) -> None:
        text = " ".join(sql.split())
        if "has_balance = 1" in text:
            self._rows = [(4,), (5,)]
        elif "FROM dbo.country" in text:
            self._rows = [(4,)]
        elif "OBJECT_ID" in text:
            self._rows = [(1,)]
        else:
            self._rows = []

    def fetchone(self) -> object:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list:
        return list(self._rows)


class _RunConn:
    def cursor(self) -> _RunCursor:
        return _RunCursor()

    def commit(self) -> None:
        pass


def _run_sdog(
    fetched: list[tuple],
    *,
    new_ids: set[int] | None = None,
) -> dict[int, tuple[int, int]]:
    """Run ``apply_cross_postings`` on country 4. Returns id → (category, modification)."""
    written: dict[int, tuple[int, int]] = {}

    def _update(_cursor, _table, ids, category_id, modification) -> None:
        for transaction_id in ids:
            written[int(transaction_id)] = (int(category_id), int(modification))

    iban_to_accounts = {iban: [account] for account, iban in _SDOG_IBAN.items()}
    by_local = {link.local_code: link.category_id for link in _SDOG_LINKS}
    patches = {
        "app.user_store.database_url": "sql",
        "app.user_store.init_user_store": None,
        "app.user_store._sql_connect": _RunConn(),
        "app.sql_catalog.coerce_center": "keizersgracht",
        "app.sql_catalog.country_for_center": "beheer_sdog",
        "shared.balance_values.country_has_balance": True,
        "shared.balance_values.dim_category_link_columns": True,
        "shared.balance_values.require_remainder_row": (3999, 3999),
        "shared.balance_values.transaction_table": "dbo.transaction_beheer_sdog",
        "app.cash_on_hand.assign_cash_on_hand": 0,
    }
    own = {
        "load_cp_rules": list(_RULES),
        "_category_ids_by_local_code": by_local,
        "_pair_legs": PairLegs(cp=1110),
        "_country_registered_accounts": set(_SDOG_IBAN),
        "_registered_accounts": iban_to_accounts,
        "_account_centers": {account: "keizersgracht" for account in _SDOG_IBAN},
        "_user_roles": {18: "source", 44: "hd", 21: "unit1111", 70: "unit1101"},
        "_account_categories": {18: 1051, 44: 1053, 17: 1054, 19: 1055, 21: 1056, 70: 1060},
        "_category_links": list(_SDOG_LINKS),
        "_load_candidates": fetched,
        "_transaction_ids_for_sources": set(new_ids or ()),
        "_refresh_category_totals": None,
    }
    with ExitStack() as stack:
        for target, value in patches.items():
            stack.enter_context(mock.patch(target, return_value=value))
        for name, value in own.items():
            stack.enter_context(mock.patch.object(cross_postings, name, return_value=value))
        stack.enter_context(mock.patch.object(cross_postings, "_update_ids", side_effect=_update))
        if new_ids is None:
            apply_cross_postings("keizersgracht")
        else:
            apply_cross_postings("keizersgracht", source_ids={"new"}, only_uncalculated=True)
    return written


def _booking(
    transaction_id: int,
    account_id: int,
    amount: str,
    counterparty: int | None,
    category_id: int,
    modification: int,
    day: date = date(2026, 3, 1),
) -> tuple:
    iban = "NL00EXTERNAL" if counterparty is None else _SDOG_IBAN[counterparty]
    return (transaction_id, 7, 2026, account_id, day, Decimal(amount), iban, category_id, modification)


class SdogRunTests(unittest.TestCase):
    def test_a_group_booking_is_written_without_a_counterpart(self) -> None:
        written = _run_sdog([_booking(1, 18, "-50", 44, 3999, -1)])
        self.assertEqual(written, {1: (1110, 1)})

    def test_amounts_and_dates_of_the_two_bookings_are_not_compared(self) -> None:
        written = _run_sdog(
            [
                _booking(1, 18, "-50", 44, 3999, -1),
                _booking(2, 44, "49.99", 18, 3999, 0, date(2026, 6, 9)),
            ]
        )
        self.assertEqual(written, {1: (1110, 1), 2: (1110, 1)})

    def test_a_menu_run_moves_an_earlier_cross_posting_to_the_group_category(self) -> None:
        written = _run_sdog(
            [
                _booking(1, 21, "-80", 44, 1111, 1),
                _booking(2, 44, "80", 21, 1110, 1),
                _booking(3, 21, "-10", 18, 1101, 1),
            ]
        )
        self.assertEqual(written, {1: (1110, 1), 3: (1110, 1)})

    def test_a_hand_row_keeps_its_category(self) -> None:
        written = _run_sdog(
            [
                _booking(1, 21, "-80", 44, 1111, 2),
                _booking(2, 44, "80", 21, 1101, 4),
            ]
        )
        self.assertEqual(written, {})

    def test_a_pair_that_would_land_on_1101_stays_uncategorized(self) -> None:
        # Without the exception source-unit writes the unit to 1110 and the centrale to 1101.
        self.assertEqual(
            assoc_pair_local_codes(
                _SDOG_LINKS, 70, 18, "keizersgracht", "keizersgracht", 1110, _RULES
            ),
            (1110, 1101),
        )
        written = _run_sdog(
            [
                _booking(1, 70, "-100", 18, 3999, -1),
                _booking(2, 18, "100", 70, 3999, -1),
            ]
        )
        self.assertEqual(written, {})

    def test_1101_and_1111_are_not_released(self) -> None:
        written = _run_sdog(
            [
                _booking(1, 18, "-5", None, 1101, 0),
                _booking(2, 21, "-6", None, 1111, 0),
                _booking(3, 18, "-7", None, 1110, 0),
            ]
        )
        # 1110 is still a cross-posting category: an unassigned row there is released.
        self.assertEqual(written, {3: (3999, -1)})

    def test_a_download_run_writes_only_the_new_group_bookings_at_minus_one(self) -> None:
        written = _run_sdog(
            [
                _booking(1, 18, "-50", 44, 3999, -1),
                _booking(2, 44, "50", 18, 3999, -1),
                _booking(3, 21, "-80", 44, 1111, 1),
                _booking(4, 19, "-9", 17, 3999, 0),
            ],
            new_ids={1, 3, 4},
        )
        self.assertEqual(written, {1: (1110, 1)})


class LoadCandidatesSqlTests(unittest.TestCase):
    def test_accounts_without_categories_omit_the_empty_in_list(self) -> None:
        class Cursor:
            def __init__(self) -> None:
                self.sql = ""
                self.params: tuple = ()

            def execute(self, sql: str, params: object) -> None:
                self.sql = sql
                self.params = tuple(params)

            def fetchall(self) -> list:
                return []

        cursor = Cursor()
        self.assertEqual(_load_candidates(cursor, "dbo.transaction_nederland", {18}, set()), [])
        self.assertNotIn("IN ()", cursor.sql)
        self.assertIn("WHERE (t.account_id IN (?))", cursor.sql)
        self.assertIn("t.bank_type <> N'Geldautomaat'", cursor.sql)
        self.assertNotIn("category_id IN", cursor.sql)
        self.assertEqual(cursor.params, (18,))

    def test_no_accounts_and_no_categories_runs_no_sql(self) -> None:
        class Cursor:
            def execute(self, sql: str, params: object) -> None:
                raise AssertionError(sql)

        self.assertEqual(_load_candidates(Cursor(), "dbo.transaction_nederland", set(), set()), [])


if __name__ == "__main__":
    unittest.main()
