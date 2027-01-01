import math
from bisect import bisect_left, bisect_right
from datetime import date, datetime
from typing import cast
lazy from collections.abc import Sequence
lazy from decimal import Decimal

from PyQt6.QtCharts import (
    QChart,
    QChartView,
    QDateTimeAxis,
    QLineSeries,
    QValueAxis,
)
from PyQt6.QtCore import QDateTime, QMargins, QPointF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QGraphicsScene,
    QWidget,
)
from src.models.user_settings import user_settings
from src.utilities.formatting import format_real
from src.utilities.not_none import not_none
from src.views.utilities.helper_functions import convert_datetime_format_to_qt
from src.views.widgets.charts.date_line_chart_callout import DateLineChartCallout


class DateLineChartView(QChartView):
    def __init__(
        self, parent: QWidget | None = None, background_color: QColor | None = None
    ) -> None:
        super().__init__(parent)

        if background_color is not None:
            self.setBackgroundBrush(background_color)

        self._font = QFont()
        self._font.setPointSize(10)

        self._font_bold = QFont()
        self._font_bold.setPointSize(12)
        self._font_bold.setBold(True)

        self._font_bold_small = QFont()
        self._font_bold_small.setPointSize(10)
        self._font_bold_small.setBold(True)

        self._chart = QChart()
        self._chart.setMinimumSize(200, 200)
        self._chart.setTitle("Chart")
        not_none(self._chart.legend()).hide()
        self._chart.setAcceptHoverEvents(True)
        self._chart.setMargins(QMargins(5, 5, 5, 5))
        self._chart.setTitleFont(self._font_bold)

        self._callout = DateLineChartCallout(self._chart)
        self._points: list[QPointF] = []

        self.setScene(QGraphicsScene(self))
        self.setChart(self._chart)
        not_none(self.scene()).addItem(self._chart)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setMouseTracking(True)
        self.setRubberBand(QChartView.RubberBand.RectangleRubberBand)

    def load_data(
        self,
        x: Sequence[date],
        y: Sequence[float | Decimal],
        title: str = "",
        y_label: str = "",
        x_label: str = "",
        y_unit: str = "",
        y_decimals: int = 2,
    ) -> None:
        self._chart.removeAllSeries()
        if hasattr(self, "_axis_x"):
            self._chart.removeAxis(self._axis_x)
        if hasattr(self, "_axis_y"):
            self._chart.removeAxis(self._axis_y)
        self._chart.setTitle(title)

        self._y_unit = " " + y_unit if y_unit else ""
        self._y_decimals = y_decimals

        self._series = QLineSeries()
        self._series.setMarkerSize(3)
        self._series.setPointsVisible(True)

        self._points = [
            QPointF(_get_milliseconds(date_), float(value))
            for date_, value in zip(x, y, strict=True)
            if math.isfinite(value)
        ]
        is_single_point = len(self._points) == 1
        if is_single_point:
            today = datetime.now(tz=user_settings.settings.time_zone).date()
            point = self._points[0]
            self._points.append(QPointF(_get_milliseconds(today), point.y()))
            self._points.sort(key=QPointF.x)
        self._series.append(self._points)

        self._chart.addSeries(self._series)

        self._axis_x = QDateTimeAxis()
        self._axis_x.setTitleText(x_label)
        self._axis_x.setTitleFont(self._font_bold_small)
        self._axis_x.setLabelsFont(self._font)
        self._axis_x.setTickCount(6)
        self._date_format = convert_datetime_format_to_qt(
            user_settings.settings.general_date_format
        )
        self._axis_x.setFormat(self._date_format)
        self._chart.addAxis(self._axis_x, Qt.AlignmentFlag.AlignBottom)
        self._series.attachAxis(self._axis_x)

        self._axis_y = QValueAxis()
        self._axis_y.setTitleText(y_label)
        self._axis_y.setTitleFont(self._font_bold_small)
        self._axis_y.setTickType(QValueAxis.TickType.TicksFixed)
        self._axis_y.setLabelsFont(self._font)
        self._chart.addAxis(self._axis_y, Qt.AlignmentFlag.AlignLeft)
        self._series.attachAxis(self._axis_y)

        if is_single_point:
            value = self._points[0].y()
            margin = 0.1 * abs(value) or 1
            self._axis_y.setRange(value - margin, value + margin)
        self._axis_y.applyNiceNumbers()

    def mouseMoveEvent(self, event: QMouseEvent | None) -> None:
        pos = self._chart.mapToValue(QPointF(not_none(event).position().toPoint()))
        x = pos.x()
        y = pos.y()

        point = self._find_nearest_point(x, y)
        if point is not None:
            x_dt = QDateTime.fromMSecsSinceEpoch(int(point.x()))
            self._callout.set_anchor(point)
            self._callout.set_text(
                f"{x_dt.toString(self._date_format)}\n"
                f"{format_real(point.y(), self._y_decimals)}" + self._y_unit
            )
            self._callout.setZValue(11)
            self._callout.update_geometry()
            self._callout.show()
        else:
            self._callout.hide()

        super().mouseMoveEvent(event)

    def wheelEvent(self, event: QWheelEvent | None) -> None:
        if not_none(event).angleDelta().y() > 0:
            self._chart.zoomIn()
        else:
            self._chart.zoomOut()
        self._callout.hide()
        return super().wheelEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:
        if not_none(event).button() == Qt.MouseButton.RightButton:
            not_none(self.chart()).zoomReset()
            self._callout.hide()
            return
        self._callout.hide()
        super().mouseReleaseEvent(event)

    def _find_nearest_point(self, x: float, y: float) -> QPointF | None:
        horizontal_axes = self._chart.axes(Qt.Orientation.Horizontal)
        if len(horizontal_axes) == 0:
            return None
        x_axis = cast("QDateTimeAxis", horizontal_axes[0])
        x_range = x_axis.max().toMSecsSinceEpoch() - x_axis.min().toMSecsSinceEpoch()
        x_dist_max = x_range / 50

        y_axis = cast("QValueAxis", self._chart.axes(Qt.Orientation.Vertical)[0])
        y_range = y_axis.max() - y_axis.min()
        y_dist_max = y_range / 50

        # the points are sorted by date, so only the near ones have to be measured
        start = bisect_right(self._points, x - x_dist_max, key=QPointF.x)
        end = bisect_left(self._points, x + x_dist_max, key=QPointF.x)
        points = [
            point
            for point in self._points[start:end]
            if abs(point.y() - y) < y_dist_max
        ]
        return min(
            points,
            # relative to the axes, whose units are different
            key=lambda point: math.hypot(
                (point.x() - x) / x_range, (point.y() - y) / y_range
            ),
            default=None,
        )


def _get_milliseconds(date_: date) -> int:
    return QDateTime(datetime.combine(date_, datetime.min.time())).toMSecsSinceEpoch()
