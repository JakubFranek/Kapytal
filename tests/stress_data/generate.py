"""Generates large but realistic data files for profiling and stress testing.

Run from the root of the repository:

    .venv/bin/python -m tests.stress_data.generate
    .venv/bin/python -m tests.stress_data.generate 50000 --output-dir /some/folder

By default creates saved_data/stress_10k.json, stress_100k.json and stress_1m.json.
The same number of transactions and seed always result in the same data.

WARNING: Kapytal backs up every file it opens and deletes the oldest backups above the
size limit. Opening the largest file (over 500 MB) can delete backups of your real data.
Change the backup directory or the limit in Settings first.

The generator simulates a household month by month and keeps track of its balances and
shares. It writes the serialized form directly, because adding transactions to
a RecordKeeper one by one updates the whole Account every time."""

import argparse
import json
import math
from calendar import monthrange
from collections import defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import partial
from itertools import accumulate
from operator import itemgetter
from pathlib import Path
from random import Random
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.utilities import constants
from src.utilities.atomic_write import write_atomically
from tests.stress_data.vocabulary import (
    ADJECTIVES,
    DESTINATIONS,
    EMPLOYERS,
    EXPENSES,
    GENERAL_TAGS,
    GIFT,
    GROCERIES,
    INCOMES,
    INGREDIENTS,
    NOUNS,
    PENSION_FUND,
    PEOPLE,
    PROJECT_CATEGORIES,
    PROJECTS,
    SECURITIES,
    SURNAMES,
    TOWNS,
    TRIP_EXPENSES,
    CashFlow,
    SecurityInfo,
)

SAVED_DATA_PATH = Path(__file__).parents[2] / constants.SAVED_DATA_FOLDER_NAME
DEFAULT_TRANSACTION_COUNTS = (10_000, 100_000, 1_000_000)
MIN_TRANSACTION_COUNT = 1_000

LAST_YEAR = 2025
FIRST_BITCOIN_DATE = date(2014, 1, 1)
TIME_ZONE = ZoneInfo("Europe/Prague")
YEARLY_INFLATION = 1.02

BASE_CURRENCY = "EUR"
BITCOIN = "BTC"
CURRENCY_DECIMALS = {
    "EUR": 2, "CZK": 2, "USD": 2, "GBP": 2, "PLN": 2, "CHF": 2, BITCOIN: 8,
}  # fmt: skip
# (first rate, latest rate, daily volatility), amount of currency for 1 EUR
EXCHANGE_RATES = {
    "CZK": (30.0, 24.3, 0.003),
    "USD": (1.05, 1.17, 0.005),
    "GBP": (0.68, 0.87, 0.004),
    "PLN": (4.1, 4.23, 0.004),
    "CHF": (1.45, 0.93, 0.003),
}
CASH_CURRENCIES = tuple(EXCHANGE_RATES)  # of the wallets used on trips

HOUSEHOLD = "Shared/Household"
SHARED_SAVINGS = "Shared/Savings"

SPLIT_PROBABILITY = 0.2
SHARED_EXPENSE_PROBABILITY = 0.12
TRIP_SHARE = 0.06  # of all transactions
TRIP_PAYEE_SHARE = 0.3  # of all payees
ONE_OFF_PAYEE_SHARE = 0.35  # of all payees
SPENDING_RESERVE = 1.3  # monthly spendings kept on the main account after payday

type Event = tuple[datetime, Callable[[datetime], None]]


@dataclass(frozen=True)
class Scale:
    """More transactions mean a longer history, more people and more transactions per
    person. Payees and tags grow slower than transactions."""

    months: int
    people: int
    payees: int

    @staticmethod
    def from_transaction_count(count: int) -> Scale:
        magnitude = math.log10(count / 10_000)
        return Scale(
            months=round(12 * min(max(10 + 7.5 * magnitude, 2), 25)),
            people=min(max(round(2 ** (1 + magnitude)), 1), len(PEOPLE)),
            payees=round(400 * 10 ** (0.7 * magnitude)),
        )


class Person:
    def __init__(self, name: str) -> None:
        self.name = name
        self.employer = ""
        self.main = f"{name}/Current Accounts/Alpha Bank"
        self.card = f"{name}/Current Accounts/Brookside Bank"
        self.savings = f"{name}/Savings Accounts/Cool Bank"
        self.wallet = f"{name}/Wallet"
        self.broker = f"{name}/Investments/Broker"
        self.pension = f"{name}/Investments/Pension Plan"
        self.bitcoin = f"{name}/Investments/Bitcoin"

    @property
    def cash_accounts(self) -> dict[str, str]:
        """Account paths and their currencies"""
        return {
            self.main: BASE_CURRENCY,
            self.card: BASE_CURRENCY,
            self.savings: BASE_CURRENCY,
            self.wallet: BASE_CURRENCY,
            f"{self.broker}/EUR": "EUR",
            f"{self.broker}/USD": "USD",
            f"{self.pension}/EUR": "EUR",
            self.bitcoin: BITCOIN,
        }

    @property
    def security_accounts(self) -> tuple[str, str]:
        return (f"{self.broker}/Securities", f"{self.pension}/Securities")


@dataclass(frozen=True)
class Trip:
    person: Person
    city: str
    currency: str
    tag: str
    payees: tuple[tuple[CashFlow, str], ...]


@dataclass(frozen=True)
class Project:
    tag: str
    start: date
    end: date


class DailySeries:
    """Random walk between two values, which changes only on business days."""

    def __init__(
        self,
        rng: Random,
        start: date,
        end: date,
        limits: tuple[float, float],
        volatility: float,
        decimals: int,
    ) -> None:
        first, last = limits
        days = (end - start).days
        self._start = start
        self._decimals = decimals
        walk = [0.0, *accumulate(rng.gauss(0, volatility) for _ in range(days))]
        growth = math.log(last / first)
        self._values: list[float] = []
        for day, noise in enumerate(walk):
            if self._values and not self._is_business_day(day):
                self._values.append(self._values[-1])
                continue
            exponent = noise + (growth - walk[-1]) * day / days
            value = round(first * math.exp(exponent), decimals)
            self._values.append(max(value, 10**-decimals))

    def __getitem__(self, date_: date) -> float:
        return self._values[max((date_ - self._start).days, 0)]

    def _is_business_day(self, day: int) -> bool:
        return (self._start + timedelta(days=day)).weekday() < 5

    def get_pairs(self) -> list[tuple[str, str]]:
        return [
            (
                (self._start + timedelta(days=day)).isoformat(),
                f"{value:.{self._decimals}f}",
            )
            for day, value in enumerate(self._values)
            if self._is_business_day(day)
        ]


class PayeePool:
    """Regular payees of a CashFlow. The first ones are used much more often."""

    def __init__(self, names: Iterable[str]) -> None:
        self._names = tuple(names)
        self._cum_weights = tuple(
            accumulate(1 / rank for rank in range(1, len(self._names) + 1))
        )

    def choose(self, rng: Random) -> str:
        return rng.choices(self._names, cum_weights=self._cum_weights)[0]


class StressDataGenerator:
    """Amounts are integers in the smallest units of the currency (e.g. cents)."""

    def __init__(self, transaction_count: int, seed: int = 0) -> None:
        if transaction_count < MIN_TRANSACTION_COUNT:
            raise ValueError(f"At least {MIN_TRANSACTION_COUNT} transactions required.")
        self._transaction_count = transaction_count
        self._scale = Scale.from_transaction_count(transaction_count)
        self._rng = Random(seed)  # noqa: S311
        self._people = [Person(name) for name in PEOPLE[: self._scale.people]]

        last_month = LAST_YEAR * 12 + 11
        self._months = [
            divmod(month, 12)
            for month in range(last_month - self._scale.months + 1, last_month + 1)
        ]
        self._months = [(year, month + 1) for year, month in self._months]
        self._start = date(*self._months[0], 1)
        self._end = date(LAST_YEAR, 12, 31)

        # each one is a tuple of timestamp, UUID and serialized data
        self._transactions: list[tuple[float, str, dict[str, Any]]] = []
        self._used_payees: set[str] = set()
        self._used_tags: set[str] = set()
        self._holdings: dict[str, dict[SecurityInfo, int]] = {
            path: {} for person in self._people for path in person.security_accounts
        }
        # expenses which can still be refunded
        self._recent_expenses: deque[dict[str, Any]] = deque(maxlen=300)

        self._create_market_data()
        self._create_payees()
        self._create_budget()
        self._create_cash_accounts()
        self._create_trips()
        self._create_projects()

        self._random_actions = (
            self._add_random_expense,
            self._add_random_transfer,
            self._add_random_income,
            self._add_refund,
            self._add_random_security_transaction,
            self._add_security_transfer,
        )
        self._random_action_weights = tuple(accumulate((91, 5.5, 1.8, 0.7, 0.95, 0.05)))

    # Preparation ----------------------------------------------------------------------

    def _create_market_data(self) -> None:
        # the first rate must precede all transactions
        start = self._start - timedelta(days=7)
        self._exchange_rates = {
            code: DailySeries(self._rng, start, self._end, (first, last), volatility, 4)
            for code, (first, last, volatility) in EXCHANGE_RATES.items()
        }
        self._bitcoin_start = max(start, FIRST_BITCOIN_DATE)
        years_of_bitcoin = (self._end - self._bitcoin_start).days / 365
        self._bitcoin_price = DailySeries(
            self._rng,
            self._bitcoin_start,
            self._end,
            (75_000 / 1.6**years_of_bitcoin, 75_000),
            volatility=0.03,
            decimals=2,
        )
        years = (self._end - start).days / 365
        self._securities = SECURITIES[: 4 * len(self._people)]
        self._prices = {
            security: DailySeries(
                self._rng,
                start,
                self._end,
                (
                    security.price / (1 + security.yearly_growth) ** years,
                    security.price,
                ),
                volatility=0.004 if security.type_ == PENSION_FUND else 0.011,
                decimals=2,
            )
            for security in self._securities
        }

    def _create_payees(self) -> None:
        self._known_payees = {
            merchant
            for cash_flow in (*EXPENSES, *TRIP_EXPENSES, *INCOMES)
            for merchant in cash_flow.merchants
        }
        regular_payees = self._scale.payees * (
            1 - TRIP_PAYEE_SHARE - ONE_OFF_PAYEE_SHARE
        )
        total_weight = sum(expense.weight for expense in EXPENSES if expense.venues)
        self._payee_pools: dict[CashFlow, PayeePool] = {}
        for expense in EXPENSES:
            names = list(expense.merchants)
            if expense.venues:
                count = math.ceil(regular_payees * expense.weight / total_weight)
                names += [
                    self._make_payee(self._rng.choice(expense.venues))
                    for _ in range(count - len(names))
                ]
            self._payee_pools[expense] = PayeePool(names)
        self._one_off_payee_probability = (
            self._scale.payees * ONE_OFF_PAYEE_SHARE / self._transaction_count
        )

    def _create_budget(self) -> None:
        """Income is derived from the expected expenses, so that people neither go
        bankrupt nor become too rich."""

        average_expense = sum(
            expense.weight * expense.median * math.exp(expense.spread**2 / 2)
            for expense in EXPENSES
        ) / sum(expense.weight for expense in EXPENSES)
        transactions_per_person = (
            self._transaction_count / self._scale.months / len(self._people)
        )
        self._spending = 100 * average_expense * transactions_per_person
        self._rent = 100 * (600 + 200 * len(self._people))
        self._salary = 1.25 * self._spending + 1.7 * self._rent / len(self._people)

    def _create_cash_accounts(self) -> None:
        self._currencies = {
            HOUSEHOLD: BASE_CURRENCY,
            SHARED_SAVINGS: BASE_CURRENCY,
        }
        for code in CASH_CURRENCIES:
            self._currencies[f"Shared/Travel Cash/{code}"] = code
        for person in self._people:
            self._currencies |= person.cash_accounts

        inflation = self._get_inflation(self._start)
        self._balances = dict.fromkeys(self._currencies, 0)
        self._balances[HOUSEHOLD] = round(2 * self._rent * inflation)
        for person in self._people:
            self._balances[person.main] = round(self._spending * inflation)
            self._balances[person.savings] = round(4 * self._spending * inflation)
        self._initial_balances = self._balances.copy()

    def _create_trips(self) -> None:
        """Everyone goes on one trip a year, each in a different month."""

        trip_count = len(self._people) * self._scale.months / 12
        self._expenses_per_trip = round(
            TRIP_SHARE * self._transaction_count / trip_count
        )
        payees_per_trip = math.ceil(self._scale.payees * TRIP_PAYEE_SHARE / trip_count)
        weights = [expense.weight for expense in TRIP_EXPENSES]

        self._trips: dict[tuple[int, int], Trip] = {}
        for year in range(self._start.year, LAST_YEAR + 1):
            # weighted sampling without replacement, summer months are preferred
            months = sorted(
                range(1, 13),
                key=lambda month: self._rng.random() ** (1 / (4 - abs(month - 7) / 2)),
                reverse=True,
            )
            for person, month in zip(self._people, months, strict=False):
                if (year, month) not in self._months:
                    continue
                city, currency = self._rng.choice(DESTINATIONS)
                expenses = self._rng.choices(TRIP_EXPENSES, weights, k=payees_per_trip)
                self._trips[year, month] = Trip(
                    person=person,
                    city=city,
                    currency=currency,
                    tag=f"vacation {city} {month}/{year}",
                    payees=tuple(
                        (expense, self._make_payee(self._choose_venue(expense), city))
                        for expense in expenses
                    ),
                )

    def _create_projects(self) -> None:
        count = round(len(self._people) * self._scale.months / 12 / 4)
        self._projects: dict[str, Project] = {}
        for _ in range(count):
            start = self._start + timedelta(
                days=self._rng.randrange((self._end - self._start).days)
            )
            tag = f"{self._rng.choice(PROJECTS)} {start.year}"
            end = start + timedelta(days=self._rng.randint(60, 300))
            self._projects[tag] = Project(tag, start, end)

    def _choose_venue(self, expense: CashFlow) -> str:
        return self._rng.choice(expense.venues)

    def _make_payee(self, venue: str, city: str | None = None) -> str:
        """Returns a name which was not used yet."""

        while True:
            style = self._rng.randrange(3)
            if style == 0:
                name = f"{self._rng.choice(SURNAMES)}'s {venue}"
            elif style == 1:
                name = (
                    f"{self._rng.choice(ADJECTIVES)} {self._rng.choice(NOUNS)} {venue}"
                )
            else:
                name = f"{venue} {self._rng.choice(NOUNS)}"
            if city is not None:
                name = f"{name}, {city}"
            if name in self._known_payees:
                name = f"{name} ({self._rng.choice(TOWNS)})"
            if name not in self._known_payees:
                self._known_payees.add(name)
                return name

    # Simulation -----------------------------------------------------------------------

    def generate(self) -> dict[str, Any]:
        """Returns the content of a data file."""

        # December is the busiest month
        weights = [
            self._rng.uniform(0.9, 1.1) * (1.2 if month == 12 else 1)
            for _, month in self._months
        ]
        total_weight = sum(weights)
        for month, cum_weight in zip(self._months, accumulate(weights), strict=True):
            target = round(self._transaction_count * cum_weight / total_weight)
            self._simulate_month(month, target - len(self._transactions))
        return self._serialize()

    def _simulate_month(self, month: tuple[int, int], transaction_count: int) -> None:
        """Every event adds exactly one transaction."""

        events = [*self._plan_regular_events(month), *self._plan_trip_events(month)]
        del events[transaction_count:]
        random_actions = self._rng.choices(
            self._random_actions,
            cum_weights=self._random_action_weights,
            k=transaction_count - len(events),
        )
        last_day = monthrange(*month)[1]
        events += [
            (self._get_datetime(month, self._rng.randint(1, last_day)), action)
            for action in random_actions
        ]
        for datetime_, action in sorted(events, key=itemgetter(0)):
            action(datetime_)

    def _plan_regular_events(self, month: tuple[int, int]) -> list[Event]:
        year, month_number = month
        last_day = monthrange(year, month_number)[1]
        events: list[Event] = []

        def plan(
            day: int,
            action: Callable[..., None],
            *args: object,
            hour: int | None = None,
        ) -> None:
            events.append(
                (self._get_datetime(month, day, hour), partial(action, *args))
            )

        plan(15, self._pay_rent)
        plan(16, self._pay_household_bill, "Bills/Internet", 40, "V-Mobile", "internet")
        plan(17, self._pay_household_bill, "Insurance/Life", 45, "SafeLife", "")
        for index, person in enumerate(self._people):
            if not person.employer or (month_number == 1 and self._rng.random() < 0.15):
                person.employer = self._rng.choice(EMPLOYERS)
            plan(10, self._pay_salary, person, hour=6)
            plan(11, self._pay_household_contribution, person)
            plan(12, self._balance_savings, person)
            plan(13, self._pay_subscription, person)
            plan(last_day, self._pay_interest, person, hour=23)

            phase = (month_number + index) % 4
            if phase == 0:
                plan(18, self._deposit_to_broker, person, "EUR")
                plan(19, self._buy_security, person.broker, "EUR")
            elif phase == 1:
                plan(18, self._pay_pension_contribution, person)
                plan(19, self._buy_security, person.pension, "EUR")
            elif phase == 2:
                plan(18, self._deposit_to_broker, person, "USD")
                plan(19, self._buy_security, person.broker, "USD")
            else:
                plan(18, self._buy_bitcoin, person)
        return events

    def _plan_trip_events(self, month: tuple[int, int]) -> list[Event]:
        events: list[Event] = []
        year, month_number = month
        next_month = (year + month_number // 12, month_number % 12 + 1)
        next_trip = self._trips.get(next_month)
        if next_trip is not None:
            for action in (self._book_flight, self._book_hotel):
                day = self._rng.randint(5, 25)
                events.append(
                    (self._get_datetime(month, day), partial(action, next_trip))
                )

        trip = self._trips.get(month)
        if trip is not None:
            first_day = self._rng.randint(2, 15)
            last_day = first_day + self._rng.randint(3, 12)
            if trip.currency != BASE_CURRENCY:
                exchange = partial(self._exchange_travel_cash, trip)
                events.append((self._get_datetime(month, first_day - 1), exchange))
            action = partial(self._add_trip_expense, trip)
            events += [
                (
                    self._get_datetime(month, self._rng.randint(first_day, last_day)),
                    action,
                )
                for _ in range(self._expenses_per_trip)
            ]
        return events

    # Regular events -------------------------------------------------------------------

    def _pay_salary(self, person: Person, datetime_: datetime) -> None:
        salary = self._get_salary(datetime_)
        amounts = {
            "Employment/Salary": _round(salary * 0.95, 100),
            "Employment/Benefits": _round(salary * 0.05, 100),
        }
        description = f"{datetime_ - timedelta(days=15):%B} salary"
        if datetime_.month == 12:
            amounts["Employment/Bonus"] = _round(salary * 0.3, 100)
            description += " (w/ bonus)"
        self._add_cash_transaction(
            datetime_, "INCOME", person.main, person.employer, description, amounts
        )

    def _pay_household_contribution(self, person: Person, datetime_: datetime) -> None:
        costs = 1.5 * self._rent * self._get_inflation(datetime_)
        missing = 2 * costs - self._balances[HOUSEHOLD]
        amount = max(_round(missing / len(self._people), 100), 50_00)
        self._add_transfer(
            datetime_, person.main, HOUSEHOLD, amount, "household contribution"
        )

    def _balance_savings(self, person: Person, datetime_: datetime) -> None:
        """Saves what is left on the main account, or tops it up if needed."""

        reserve = SPENDING_RESERVE * self._spending * self._get_inflation(datetime_)
        surplus = _round(self._balances[person.main] - reserve, 100)
        savings = self._balances[person.savings] // 100 * 100
        if surplus < 0 and savings > 0:
            amount = min(-surplus, savings)
            self._add_transfer(datetime_, person.savings, person.main, amount)
        else:
            amount = max(surplus, 10_00)
            self._add_transfer(datetime_, person.main, person.savings, amount)

    def _pay_subscription(self, person: Person, datetime_: datetime) -> None:
        amount = _round(12_00 * self._get_inflation(datetime_), 10)
        amounts = {"Digital goods/Subscriptions": amount}
        self._add_cash_transaction(
            datetime_,
            "EXPENSE",
            person.main,
            "Movieflix",
            "monthly subscription",
            amounts,
        )

    def _pay_interest(self, person: Person, datetime_: datetime) -> None:
        amount = max(self._balances[person.savings] * 15 // 12_000, 1)
        amounts = {"Interest": amount}
        self._add_cash_transaction(
            datetime_, "INCOME", person.savings, "Cool Bank", "", amounts
        )

    def _pay_rent(self, datetime_: datetime) -> None:
        rent = self._rent * self._get_inflation(datetime_)
        amounts = {
            "Housing/Rent": _round(rent, 100),
            "Housing/Electricity": _round(rent * 0.12, 100),
            "Housing/Water": _round(rent * 0.08, 100),
        }
        description = f"rent for {datetime_ + timedelta(days=30):%B}"
        self._add_cash_transaction(
            datetime_, "EXPENSE", HOUSEHOLD, "Landlord", description, amounts
        )

    def _pay_household_bill(
        self,
        category: str,
        euros: int,
        payee: str,
        description: str,
        datetime_: datetime,
    ) -> None:
        amounts = {category: _round(100 * euros * self._get_inflation(datetime_), 100)}
        self._add_cash_transaction(
            datetime_, "EXPENSE", HOUSEHOLD, payee, description, amounts
        )

    def _pay_pension_contribution(self, person: Person, datetime_: datetime) -> None:
        amounts = {
            "Employment/Benefits": _round(self._get_salary(datetime_) * 0.1, 100)
        }
        self._add_cash_transaction(
            datetime_,
            "INCOME",
            f"{person.pension}/EUR",
            person.employer,
            "employer pension contribution",
            amounts,
        )

    def _deposit_to_broker(
        self, person: Person, currency: str, datetime_: datetime
    ) -> None:
        amount = _round(self._get_salary(datetime_) * self._rng.uniform(0.1, 0.3), 1000)
        self._add_transfer(
            datetime_,
            person.main,
            f"{person.broker}/{currency}",
            max(amount, 100_00),
            "" if currency == BASE_CURRENCY else f"exchanging EUR for {currency}",
        )

    def _buy_bitcoin(self, person: Person, datetime_: datetime) -> None:
        if datetime_.date() <= self._bitcoin_start:
            self._add_transfer(datetime_, person.main, SHARED_SAVINGS, 100_00)
            return
        amount = self._rng.choice((50_00, 100_00, 200_00))
        self._add_transfer(datetime_, person.main, person.bitcoin, amount, "buying BTC")

    # Trips ----------------------------------------------------------------------------

    def _book_flight(self, trip: Trip, datetime_: datetime) -> None:
        amounts = {"Transport/Flight": self._get_random_amount(datetime_, 220, 0.4)}
        self._add_trip_transaction(
            datetime_, trip, "Bizzair", f"flight tickets to {trip.city}", amounts
        )

    def _book_hotel(self, trip: Trip, datetime_: datetime) -> None:
        amounts = {"Travel/Accommodation": self._get_random_amount(datetime_, 480, 0.4)}
        payee = self._make_payee("Hotel", trip.city)
        self._add_trip_transaction(
            datetime_, trip, payee, f"hotel in {trip.city}", amounts
        )

    def _exchange_travel_cash(self, trip: Trip, datetime_: datetime) -> None:
        # about a half is paid in cash
        amount = max(_round(self._expenses_per_trip * 10_00, 10000), 100_00)
        self._add_transfer(
            datetime_,
            trip.person.main,
            f"Shared/Travel Cash/{trip.currency}",
            amount,
            f"{trip.currency} for {trip.city}",
        )

    def _add_trip_expense(self, trip: Trip, datetime_: datetime) -> None:
        expense, payee = self._rng.choice(trip.payees)
        if self._rng.random() < 0.2:
            payee = expense.merchants[0]
        amount = self._get_random_amount(datetime_, expense.median, expense.spread)
        account = trip.person.main
        if trip.currency != BASE_CURRENCY:
            cash_account = f"Shared/Travel Cash/{trip.currency}"
            cash_amount = self._convert(amount, account, cash_account, datetime_)
            if cash_amount <= self._balances[cash_account]:
                account, amount = cash_account, cash_amount
        self._add_trip_transaction(
            datetime_,
            trip,
            payee,
            self._rng.choice(("", *expense.descriptions)),
            self._split_amount(expense, amount),
            account,
        )

    def _add_trip_transaction(
        self,
        datetime_: datetime,
        trip: Trip,
        payee: str,
        description: str,
        amounts: dict[str, int],
        account: str | None = None,
    ) -> None:
        total = sum(amounts.values())
        tags = {trip.tag: total}
        if self._rng.random() < 0.5:
            tags |= self._get_shared_tags(trip.person, total)
        self._add_cash_transaction(
            datetime_,
            "EXPENSE",
            account or trip.person.main,
            payee,
            description,
            amounts,
            tags,
        )

    # Random events --------------------------------------------------------------------

    def _add_random_expense(self, datetime_: datetime) -> None:
        person = self._rng.choice(self._people)
        expense = self._rng.choices(EXPENSES, cum_weights=EXPENSE_CUM_WEIGHTS)[0]
        amount = self._get_random_amount(datetime_, expense.median, expense.spread)

        if expense.venues and self._rng.random() < self._one_off_payee_probability:
            payee = self._make_payee(self._choose_venue(expense))
        else:
            payee = self._payee_pools[expense].choose(self._rng)

        account = self._rng.choice((person.main, person.card, person.wallet))
        if amount > self._balances[account]:
            account = person.main

        self._add_cash_transaction(
            datetime_,
            "EXPENSE",
            account,
            payee,
            self._get_expense_description(expense),
            self._split_amount(expense, amount),
            self._get_expense_tags(datetime_, person, expense, amount),
        )

    def _get_expense_description(self, expense: CashFlow) -> str:
        if self._rng.random() < 0.4:
            return ""
        if expense.category == GROCERIES:
            items = self._rng.sample(INGREDIENTS, k=self._rng.randint(1, 3))
            return f"grocery haul: {', '.join(items)}"
        return self._rng.choice(expense.descriptions)

    def _get_expense_tags(
        self, datetime_: datetime, person: Person, expense: CashFlow, amount: int
    ) -> dict[str, int]:
        tags: dict[str, int] = {}
        if self._rng.random() < SHARED_EXPENSE_PROBABILITY:
            tags |= self._get_shared_tags(person, amount)
        if self._rng.random() < 0.04:
            tags[self._rng.choice(GENERAL_TAGS)] = amount
        if expense.category == GIFT and datetime_.month == 12:
            tags[f"Christmas {datetime_.year}"] = amount
        if expense.category in PROJECT_CATEGORIES:
            for project in self._projects.values():
                if (
                    project.start <= datetime_.date() <= project.end
                    and self._rng.random() < 0.5
                ):
                    tags[project.tag] = amount
        return tags

    def _get_shared_tags(self, person: Person, amount: int) -> dict[str, int]:
        partner_index = self._people.index(person) ^ 1  # people form pairs
        if partner_index >= len(self._people):
            return {}
        partner = self._people[partner_index]
        tags = {f"{partner.name} owes {person.name}": amount // 2}
        if self._rng.random() < 0.5:
            tags["together"] = amount
        return tags

    def _add_random_transfer(self, datetime_: datetime) -> None:
        person = self._rng.choice(self._people)
        # accounts which are used for expenses are topped up most often
        recipient, description = self._rng.choices(
            (
                (person.wallet, "ATM withdrawal"),
                (person.card, "topping up card"),
                (HOUSEHOLD, "household expenses"),
                (SHARED_SAVINGS, ""),
                (self._rng.choice(self._people).card, "expense reimbursement"),
            ),
            (35, 40, 5, 5, 15),
        )[0]
        spending = self._spending * self._get_inflation(datetime_)
        amount = max(_round(spending * self._rng.uniform(0.02, 0.15), 1000), 20_00)
        if self._balances[recipient] > max(spending, amount):
            sender, recipient, description = recipient, person.savings, "saving more"
        else:
            sender = person.main
        self._add_transfer(datetime_, sender, recipient, amount, description)

    def _add_random_income(self, datetime_: datetime) -> None:
        person = self._rng.choice(self._people)
        income = self._rng.choices(INCOMES, INCOME_WEIGHTS)[0]
        amount = self._get_random_amount(datetime_, income.median, income.spread)
        self._add_cash_transaction(
            datetime_,
            "INCOME",
            self._rng.choice((person.main, person.card)),
            self._rng.choice(income.merchants),
            self._rng.choice(("", *income.descriptions)),
            {income.category: amount},
        )

    def _add_refund(self, datetime_: datetime) -> None:
        """Refunds the same ratio of all categories and tags, which always satisfies
        the limits enforced by RefundTransaction."""

        if not self._recent_expenses:
            self._add_random_expense(datetime_)
            return
        index = self._rng.randrange(len(self._recent_expenses))
        expense = self._recent_expenses[index]
        del self._recent_expenses[index]  # only one refund per expense

        ratio = self._rng.choice((1, 1, 1, 0.75, 0.5, 0.25))
        amounts = {
            category: math.ceil(amount * ratio)
            for category, amount in expense["amounts"].items()
        }
        total = sum(expense["amounts"].values())
        refunded = sum(amounts.values())
        tags = {
            tag: (2 * amount * refunded + total) // (2 * total)
            for tag, amount in expense["tags"].items()
        }
        self._balances[expense["account"]] += refunded
        currency = self._currencies[expense["account"]]
        self._add_transaction(
            datetime_,
            "RefundTransaction",
            self._rng.choice(("", "returned goods", "cancelled order", "complaint")),
            {
                "account_path": expense["account"],
                "refunded_transaction_uuid": expense["uuid"],
                "payee_name": expense["payee"],
                "category_amount_pairs": _format_pairs(amounts, currency),
                "tag_amount_pairs": _format_pairs(tags, currency),
            },
        )

    # Securities -----------------------------------------------------------------------

    def _add_random_security_transaction(self, datetime_: datetime) -> None:
        person = self._rng.choice(self._people)
        folder = self._rng.choice((person.broker, person.broker, person.pension))
        holdings = self._holdings[f"{folder}/Securities"]
        if not holdings or self._rng.random() < 0.4:
            currency = self._rng.choice(("EUR", "USD"))
            self._buy_security(
                folder, "EUR" if folder == person.pension else currency, datetime_
            )
            return

        security = self._rng.choice(tuple(holdings))
        price = self._get_price(security, datetime_)
        if self._rng.random() < 0.65:
            dividend = max(round(price * self._rng.uniform(0.003, 0.01)), 1)
            shares = holdings[security]
            self._add_security_transaction(
                datetime_, "DIVIDEND", folder, security, shares, dividend, "dividend"
            )
            return
        shares = math.ceil(holdings[security] * self._rng.choice((0.25, 0.5, 1)))
        self._add_security_transaction(
            datetime_, "SELL", folder, security, shares, price
        )

    def _buy_security(self, folder: str, currency: str, datetime_: datetime) -> None:
        """Invests most of the cash, or deposits more if there is not enough."""

        is_pension = folder.endswith("Pension Plan")
        security = self._rng.choice(
            [
                security
                for security in self._securities
                if security.currency == currency
                and (security.type_ == PENSION_FUND) == is_pension
            ]
        )
        price = self._get_price(security, datetime_)
        cash_account = f"{folder}/{currency}"
        shares = int(self._balances[cash_account] * self._rng.uniform(0.6, 1) / price)
        if shares > 0:
            self._add_security_transaction(
                datetime_, "BUY", folder, security, shares, price
            )
            return
        person = next(
            person
            for person in self._people
            if folder in (person.broker, person.pension)
        )
        self._add_transfer(datetime_, person.main, cash_account, 200_00, "investing")

    def _add_security_transfer(self, datetime_: datetime) -> None:
        """Moves shares to a different broker account, or to the pension account if
        there is only one person."""

        sender = self._rng.choice(self._people)
        recipient = self._rng.choice(self._people)
        sender_path = f"{sender.broker}/Securities"
        recipient_path = f"{recipient.broker}/Securities"
        if recipient is sender:
            recipient_path = f"{sender.pension}/Securities"
        # shares in the pension account can be sold only for EUR
        securities = [
            security
            for security in self._holdings[sender_path]
            if security.currency == BASE_CURRENCY
        ]
        if not securities:
            self._add_random_security_transaction(datetime_)
            return
        security = self._rng.choice(securities)
        shares = math.ceil(self._holdings[sender_path][security] / 2)
        self._change_shares(sender_path, security, -shares)
        self._change_shares(recipient_path, security, shares)
        self._add_transaction(
            datetime_,
            "SecurityTransfer",
            f"moving {security.name} shares",
            {
                "security_name": security.name,
                "shares": _format_normalized(shares),
                "sender_path": sender_path,
                "recipient_path": recipient_path,
                "tag_names": [],
            },
        )

    def _change_shares(self, account: str, security: SecurityInfo, change: int) -> None:
        holdings = self._holdings[account]
        holdings[security] = holdings.get(security, 0) + change
        if holdings[security] == 0:
            del holdings[security]

    # Amounts --------------------------------------------------------------------------

    def _get_datetime(
        self, month: tuple[int, int], day: int, hour: int | None = None
    ) -> datetime:
        if hour is None:
            hour = self._rng.randint(8, 21)
        minute = self._rng.randrange(60)
        return datetime(*month, day, hour, minute, tzinfo=TIME_ZONE)

    @staticmethod
    def _get_inflation(date_: date) -> float:
        """Ratio of prices compared to the last year"""
        return YEARLY_INFLATION ** (date_.year - LAST_YEAR)

    def _get_salary(self, date_: date) -> float:
        return self._salary * self._get_inflation(date_)

    def _get_random_amount(self, date_: date, median: float, spread: float) -> int:
        amount = 100 * self._rng.lognormvariate(math.log(median), spread)
        amount *= self._get_inflation(date_)
        # some prices are round
        digits = self._rng.choice((0, 0, 1, 1, 2))
        return max(round(amount) // 10**digits * 10**digits, 50)

    def _split_amount(self, expense: CashFlow, amount: int) -> dict[str, int]:
        if expense.split_category and self._rng.random() < SPLIT_PROBABILITY:
            part = math.ceil(amount * self._rng.uniform(0.1, 0.5))
            return {expense.category: amount - part, expense.split_category: part}
        return {expense.category: amount}

    def _get_price(self, security: SecurityInfo, datetime_: datetime) -> int:
        return round(100 * self._prices[security][datetime_.date()])

    def _convert(
        self, amount: int, sender: str, recipient: str, datetime_: datetime
    ) -> int:
        """Senders of transfers between currencies always use EUR."""

        currency = self._currencies[recipient]
        if currency == self._currencies[sender]:
            return amount
        if currency == BITCOIN:
            price = self._bitcoin_price[datetime_.date()]
            # Bitcoin ATMs offer amounts with up to 6 decimals
            return max(round(amount / 100 / price * 10**6), 1) * 100
        return round(amount * self._exchange_rates[currency][datetime_.date()])

    # Serialization --------------------------------------------------------------------

    def _add_cash_transaction(
        self,
        datetime_: datetime,
        type_: str,
        account: str,
        payee: str,
        description: str,
        amounts: dict[str, int],
        tags: dict[str, int] | None = None,
    ) -> None:
        tags = tags or {}
        currency = self._currencies[account]
        total = sum(amounts.values())
        self._balances[account] += total if type_ == "INCOME" else -total
        self._used_payees.add(payee)
        self._used_tags.update(tags)
        uuid = self._add_transaction(
            datetime_,
            "CashTransaction",
            description,
            {
                "type": type_,
                "account_path": account,
                "payee_name": payee,
                "category_amount_pairs": _format_pairs(amounts, currency),
                "tag_amount_pairs": _format_pairs(tags, currency),
            },
        )
        if type_ == "EXPENSE":
            self._recent_expenses.append(
                {
                    "uuid": uuid,
                    "account": account,
                    "payee": payee,
                    "amounts": amounts,
                    "tags": tags,
                }
            )

    def _add_transfer(
        self,
        datetime_: datetime,
        sender: str,
        recipient: str,
        amount: int,
        description: str = "",
    ) -> None:
        if sender == recipient:
            raise ValueError("Sender and recipient must be different.")
        received = self._convert(amount, sender, recipient, datetime_)
        self._balances[sender] -= amount
        self._balances[recipient] += received
        self._add_transaction(
            datetime_,
            "CashTransfer",
            description,
            {
                "sender_path": sender,
                "recipient_path": recipient,
                "amount_sent": _format_amount(amount, self._currencies[sender]),
                "amount_received": _format_amount(
                    received, self._currencies[recipient]
                ),
                "tag_names": [],
            },
        )

    def _add_security_transaction(
        self,
        datetime_: datetime,
        type_: str,
        folder: str,
        security: SecurityInfo,
        shares: int,
        amount_per_share: int,
        description: str = "",
    ) -> None:
        security_account = f"{folder}/Securities"
        cash_account = f"{folder}/{security.currency}"
        total = shares * amount_per_share
        self._balances[cash_account] += -total if type_ == "BUY" else total
        if type_ != "DIVIDEND":
            change = shares if type_ == "BUY" else -shares
            self._change_shares(security_account, security, change)
        self._add_transaction(
            datetime_,
            "SecurityTransaction",
            description,
            {
                "type": type_,
                "security_name": security.name,
                "shares": _format_normalized(shares),
                "amount_per_share": _format_amount(amount_per_share, security.currency),
                "security_account_path": security_account,
                "cash_account_path": cash_account,
                "tag_names": [],
            },
        )

    def _add_transaction(
        self, datetime_: datetime, datatype: str, description: str, data: dict[str, Any]
    ) -> str:
        uuid = self._make_uuid()
        datetime_string = datetime_.isoformat()
        transaction = {
            "datatype": datatype,
            "description": description,
            "datetime": datetime_string,
            **data,
            "datetime_created": datetime_string,
            "uuid": uuid,
        }
        self._transactions.append((datetime_.timestamp(), uuid, transaction))
        return uuid

    def _make_uuid(self) -> str:
        return str(UUID(int=self._rng.getrandbits(128), version=4))

    def _serialize(self) -> dict[str, Any]:
        demo_path = SAVED_DATA_PATH / constants.DEMO_BASIC_FILE_NAME
        demo_data = json.loads(demo_path.read_text(encoding="UTF-8"))["data"]
        account_groups, accounts, root_items = self._serialize_accounts()
        # the same order as in RecordKeeper.serialize
        self._transactions.sort(key=itemgetter(0, 1))
        data = {
            "datatype": "RecordKeeper",
            "currencies": [
                {"datatype": "Currency", "code": code, "decimals": decimals}
                for code, decimals in CURRENCY_DECIMALS.items()
            ],
            "base_currency_code": BASE_CURRENCY,
            "exchange_rates": self._serialize_exchange_rates(),
            "securities": [
                {
                    "datatype": "Security",
                    "name": security.name,
                    "symbol": security.symbol,
                    "type": security.type_,
                    "currency_code": security.currency,
                    "shares_decimals": 0,
                    "uuid": self._make_uuid(),
                    "date_price_pairs": prices.get_pairs(),
                }
                for security, prices in self._prices.items()
            ],
            "account_groups": account_groups,
            "accounts": accounts,
            "root_account_items": root_items,
            "payees": sorted(self._used_payees),
            "tags": sorted(self._used_tags),
            "categories": demo_data["categories"],
            "root_income_categories": demo_data["root_income_categories"],
            "root_expense_categories": demo_data["root_expense_categories"],
            "root_dual_purpose_categories": demo_data["root_dual_purpose_categories"],
            "transactions": [data for _, _, data in self._transactions],
        }
        return {
            "version": constants.VERSION,
            "datetime_saved": datetime(LAST_YEAR + 1, 1, 1, tzinfo=UTC),
            "data": data,
        }

    def _serialize_exchange_rates(self) -> list[dict[str, Any]]:
        series = [
            (BASE_CURRENCY, code, rates) for code, rates in self._exchange_rates.items()
        ]
        series.append((BITCOIN, BASE_CURRENCY, self._bitcoin_price))
        return [
            {
                "datatype": "ExchangeRate",
                "primary_currency_code": primary,
                "secondary_currency_code": secondary,
                "date_rate_pairs": [
                    (date_, _format_normalized(rate))
                    for date_, rate in rates.get_pairs()
                ],
            }
            for primary, secondary, rates in series
        ]

    def _serialize_accounts(
        self,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Returns account groups, accounts and references to the root items."""

        account_paths = (*self._currencies, *self._holdings)
        group_paths = {
            "/".join(parts[:length])
            for parts in (path.split("/") for path in account_paths)
            for length in range(1, len(parts))
        }
        children: defaultdict[str, int] = defaultdict(int)
        groups: list[dict[str, Any]] = []
        accounts: list[dict[str, Any]] = []
        for path in sorted((*group_paths, *account_paths)):
            parent = path.rpartition("/")[0]
            index = children[parent] if parent else None
            children[parent] += 1
            item = {"path": path, "index": index}
            uuid = self._make_uuid()
            if path in group_paths:
                groups.append({"datatype": "AccountGroup", **item, "uuid": uuid})
            elif path in self._holdings:
                accounts.append({"datatype": "SecurityAccount", **item, "uuid": uuid})
            else:
                currency = self._currencies[path]
                balance = _format_amount(self._initial_balances[path], currency)
                accounts.append(
                    {
                        "datatype": "CashAccount",
                        **item,
                        "currency_code": currency,
                        "initial_balance": balance.partition(" ")[0],
                        "iban": "",
                        "uuid": uuid,
                    }
                )
        root_items = [
            {"datatype": "AccountGroup", "path": group["path"]}
            for group in groups
            if group["index"] is None
        ]
        return groups, accounts, root_items


EXPENSE_CUM_WEIGHTS = tuple(accumulate(expense.weight for expense in EXPENSES))
INCOME_WEIGHTS = tuple(income.weight for income in INCOMES)


def _round(amount: float, step: int) -> int:
    return round(amount / step) * step


def _format_amount(amount: int, currency: str) -> str:
    """Matches CashAmount.serialize, which keeps at most 4 trailing zeros."""

    decimals = CURRENCY_DECIMALS[currency]
    whole, fraction = divmod(amount, 10**decimals)
    digits = f"{fraction:0{decimals}d}"
    return f"{whole}.{digits[:4]}{digits[4:].rstrip('0')} {currency}"


def _format_pairs(amounts: dict[str, int], currency: str) -> list[str]:
    return [
        f"{name}:{_format_amount(amount, currency)}" for name, amount in amounts.items()
    ]


def _format_normalized(value: int | str) -> str:
    return str(Decimal(value).normalize())


def _get_file_name(transaction_count: int) -> str:
    for divisor, suffix in ((1_000_000, "m"), (1_000, "k")):
        if transaction_count % divisor == 0:
            return f"stress_{transaction_count // divisor}{suffix}.json"
    return f"stress_{transaction_count}.json"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "transaction_counts",
        metavar="COUNT",
        type=int,
        nargs="*",
        default=DEFAULT_TRANSACTION_COUNTS,
        help="number of transactions, each creates one file",
    )
    parser.add_argument("--output-dir", type=Path, default=SAVED_DATA_PATH)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    if min(args.transaction_counts) < MIN_TRANSACTION_COUNT:
        parser.error(f"COUNT must be at least {MIN_TRANSACTION_COUNT}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for transaction_count in args.transaction_counts:
        path = args.output_dir / _get_file_name(transaction_count)
        print(f"Generating {path}...")  # noqa: T201
        data = StressDataGenerator(transaction_count, args.seed).generate()
        text = json.dumps(data, cls=CustomJSONEncoder, ensure_ascii=False)
        write_atomically(path, text.encode("UTF-8"))


if __name__ == "__main__":
    main()
