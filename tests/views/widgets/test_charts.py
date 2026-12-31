import gc
from datetime import date
from decimal import Decimal
from typing import Any
from unittest.mock import Mock

import pytest
from PyQt6.QtCharts import QPieSeries
from PyQt6.QtCore import QDateTime, QEvent, QPointF, Qt
from PyQt6.QtGui import QColor, QMouseEvent
from src.models.model_objects.currency_objects import CashAmount, Currency
from src.models.statistics.cashflow_stats import CashFlowStats
from src.utilities.not_none import not_none
from src.views import colors
from src.views.colors import ColorRanges
from src.views.widgets.charts.cash_flow_periodic_chart_view import (
    CashFlowPeriodicChartView,
    ChartData,
)
from src.views.widgets.charts.date_line_chart_view import DateLineChartView
from src.views.widgets.charts.general_chart_callout import GeneralChartCallout
from src.views.widgets.charts.pie_chart_view import PieChartView
from src.views.widgets.charts.stacked_bar_chart_view import (
    DataSeries,
    StackedBarChartView,
)
lazy from PyQt6.QtCharts import QChartView
lazy from pytestqt.qtbot import QtBot

CZK = Currency("CZK", 2)


def _create_pie_chart(qtbot: QtBot, *data: tuple[float, str]) -> PieChartView:
    view = PieChartView(None, clickable_slices=True, background_color=None)
    qtbot.add_widget(view)
    view.load_data(data, 2, "CZK", ColorRanges.RED)
    return view


def _get_pie_series(view: PieChartView) -> QPieSeries:
    series = not_none(view.chart()).series()[0]
    assert isinstance(series, QPieSeries)
    return series


def _move_mouse(view: QChartView) -> None:
    position = QPointF(20, 20)
    button = Qt.MouseButton.NoButton
    view.mouseMoveEvent(
        QMouseEvent(
            QEvent.Type.MouseMove,
            position,
            position,
            button,
            button,
            Qt.KeyboardModifier.NoModifier,
        )
    )


def test_pie_slices_react_after_garbage_collection(qtbot: QtBot) -> None:
    """Pointing at a slice shows a bubble, and a click is reported."""

    view = _create_pie_chart(qtbot, (60, "Food"), (40, "Car"))
    clicked = Mock()
    view.signal_slice_clicked.connect(clicked)
    gc.collect()

    slice_ = _get_pie_series(view).slices()[0]
    slice_.hovered.emit(True)  # noqa: FBT003
    assert view._callout.isVisible()
    assert view._callout.text == "Food\n60.00 CZK\n60.00 % of Total"
    slice_.clicked.emit()
    clicked.assert_called_once_with("Food")


def test_small_pie_slices(qtbot: QtBot) -> None:
    """Small slices are shown as one, which is left out if it would be empty. A click
    on it does nothing, as it has no transactions of its own."""

    view = _create_pie_chart(qtbot, (60, "Food"), (40, "Car"))
    assert [slice_.label() for slice_ in _get_pie_series(view).slices()] == [
        "Food",
        "Car",
    ]

    view = _create_pie_chart(qtbot, (1000, "Food"), (1, "Car"), (2, "Fun"))
    clicked = Mock()
    view.signal_slice_clicked.connect(clicked)
    others = _get_pie_series(view).slices()[1]
    assert (others.label(), others.value()) == ("(others)", 3)
    others.clicked.emit()
    clicked.assert_not_called()


def test_colors_of_equal_pie_slices(qtbot: QtBot) -> None:
    """Each slice has its own color, also if two of them are equal."""

    view = _create_pie_chart(qtbot, (50, "Food"), (50, "Food"))
    first, second = _get_pie_series(view).slices()
    assert first.color() != second.color()


def test_bezier_colors() -> None:
    """The middle color lies between the three given colors."""

    sequence = colors.get_bezier_color_sequence(
        QColor(200, 0, 100), QColor(200, 100, 100), QColor(200, 0, 0), 3
    )
    assert [color.getRgb()[:3] for color in sequence] == [
        (200, 0, 100),
        (200, 25, 50),
        (200, 100, 100),
    ]


def _load_pie(view: Any) -> None:
    view.load_data([(1, "Food")], 2, "CZK", ColorRanges.RED)


def _load_bars(view: Any) -> None:
    view.load_data([DataSeries("Food", [CashAmount(1, CZK)])], ["2024"])


def _load_cash_flow(view: Any) -> None:
    view.load_data([CashFlowStats(CZK)], ChartData.ALL)


@pytest.mark.parametrize(
    ("create", "load"),
    [
        (
            lambda: PieChartView(None, clickable_slices=True, background_color=None),
            _load_pie,
        ),
        (lambda: StackedBarChartView(None), _load_bars),
        (lambda: CashFlowPeriodicChartView(None), _load_cash_flow),
    ],
)
def test_reload_chart(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, create: Any, load: Any
) -> None:
    """A mouse move is handled once, and old bubbles do not stay in the chart."""

    view = create()
    qtbot.add_widget(view)
    updates = Mock()
    monkeypatch.setattr(type(view), "update_callout", lambda _: updates())
    for _ in range(3):
        load(view)

    _move_mouse(view)
    updates.assert_called_once_with()
    callouts = [
        item for item in view.scene().items() if isinstance(item, GeneralChartCallout)
    ]
    assert len(callouts) == 1


def test_mouse_move_before_loading_data(qtbot: QtBot) -> None:
    """A chart without data ignores the mouse."""

    for view in (
        PieChartView(None, clickable_slices=True, background_color=None),
        StackedBarChartView(None),
        CashFlowPeriodicChartView(None),
        DateLineChartView(),
    ):
        qtbot.add_widget(view)
        _move_mouse(view)


def _create_line_chart(
    qtbot: QtBot, points: list[tuple[date, Decimal]]
) -> DateLineChartView:
    view = DateLineChartView()
    qtbot.add_widget(view)
    view.load_data([x for x, _ in points], [y for _, y in points])
    return view


@pytest.mark.parametrize("value", ["0.04", "-1000", "0"])
def test_axis_of_line_chart_with_one_point(qtbot: QtBot, value: str) -> None:
    """The point lies inside of the axis, which is not much longer than needed."""

    amount = Decimal(value)
    view = _create_line_chart(qtbot, [(date(2024, 1, 1), amount)])
    margin = float(abs(amount)) or 10
    assert float(amount) - margin < view._axis_y.min() < amount
    assert amount < view._axis_y.max() < float(amount) + margin


def test_unknown_values_of_line_chart(qtbot: QtBot) -> None:
    """Days without a known value are left out."""

    view = _create_line_chart(
        qtbot,
        [
            (date(2024, 1, 1), Decimal("NaN")),
            (date(2024, 1, 2), Decimal(5)),
            (date(2024, 1, 3), Decimal(6)),
        ],
    )
    assert [point.y() for point in view._series.points()] == [5, 6]


def test_nearest_point_of_line_chart(qtbot: QtBot) -> None:
    """Both distances are compared as they look on the screen, although the axes have
    different units. A point which is too far away is not found."""

    days = [date(2024, 1, day) for day in range(1, 32)]
    values = [Decimal(0), Decimal(100), *[Decimal(101)] * 28, Decimal(1000)]
    view = _create_line_chart(qtbot, list(zip(days, values, strict=True)))

    def find(day: int, hour: int, y: float) -> tuple[int, float] | None:
        x = QDateTime(2024, 1, day, hour, 0).toMSecsSinceEpoch()
        point = view._find_nearest_point(x, y)
        if point is None:
            return None
        found = QDateTime.fromMSecsSinceEpoch(int(point.x())).date()
        return found.day(), point.y()

    assert find(2, 1, 100) == (2, 100)
    assert find(31, 0, 995) == (31, 1000)
    assert find(15, 0, 500) is None
    assert find(1, 12, 50) is None

    # the 2nd is a bit nearer in time, but the 3rd is much nearer in value
    values[1:3] = [Decimal(85), Decimal(101)]
    view = _create_line_chart(qtbot, list(zip(days, values, strict=True)))
    assert find(2, 11, 101) == (3, 101)
