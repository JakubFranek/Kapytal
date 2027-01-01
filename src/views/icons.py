# REFACTOR: refactor the icons module


from PyQt6.QtCore import QDir, Qt
from PyQt6.QtGui import QIcon
from src.utilities import constants
from src.views import colors

# Created in setup(), because this is possible only when a QApplication exists
folder_open: QIcon
folder_closed: QIcon
security_account: QIcon
cash_account: QIcon
cash_account_empty: QIcon
select_all: QIcon
unselect_all: QIcon
select_cash_accounts: QIcon
select_security_accounts: QIcon
select_this: QIcon
income: QIcon
expense: QIcon
refund: QIcon
cash_transfer: QIcon
buy: QIcon
sell: QIcon
dividend: QIcon
security_transfer: QIcon
payee: QIcon
split_attribute: QIcon
base_currency: QIcon
question: QIcon
disk: QIcon
disk_warning: QIcon
disks: QIcon
open_file: QIcon
currency: QIcon
quit_: QIcon
security: QIcon
category: QIcon
tag: QIcon
settings: QIcon
about: QIcon
account_tree: QIcon
add_account_group: QIcon
edit_account_group: QIcon
exchange_rate: QIcon
add_cash_account: QIcon
edit_cash_account: QIcon
add_cash_transaction: QIcon
edit_cash_transaction: QIcon
add_category: QIcon
edit_category: QIcon
add_currency: QIcon
add_payee: QIcon
edit_payee: QIcon
add_security_account: QIcon
edit_security_account: QIcon
add_security: QIcon
edit_security: QIcon
set_security_price: QIcon
magnifier: QIcon
add_tag: QIcon
edit_tag: QIcon
remove_tag: QIcon
filter_: QIcon
filter_warning: QIcon
expand: QIcon
expand_below: QIcon
collapse: QIcon
add: QIcon
edit: QIcon
remove: QIcon
duplicate: QIcon
hourglass: QIcon
arrow_right: QIcon
arrow_left: QIcon
home: QIcon
bar_chart: QIcon
pie_chart: QIcon
calendar: QIcon
document_smiley: QIcon
document_clock: QIcon
document_plus: QIcon
book_question: QIcon
table: QIcon
percent: QIcon
swap: QIcon
refresh: QIcon
clipboard_text: QIcon
globe: QIcon
sum_: QIcon
securities: QIcon
password: QIcon
document_import: QIcon


def setup() -> None:
    global folder_open, folder_closed, security_account
    global cash_account, cash_account_empty
    global select_all, unselect_all
    global select_cash_accounts, select_security_accounts, select_this
    global income, expense, refund, cash_transfer, buy, sell, dividend
    global security_transfer, payee, split_attribute
    global base_currency, question, disk, disk_warning, disks
    global open_file, currency, quit_, security, category, settings
    global about, account_tree, add_account_group, edit_account_group
    global exchange_rate, add_cash_account, edit_cash_account
    global add_cash_transaction, edit_cash_transaction
    global add_category, edit_category, add_currency
    global add_payee, edit_payee
    global add_security_account, edit_security_account
    global add_security, edit_security, set_security_price
    global magnifier
    global tag, add_tag, edit_tag, remove_tag
    global filter_, filter_warning
    global expand, expand_below, collapse
    global add, edit, remove, duplicate
    global hourglass
    global arrow_right, arrow_left, home
    global bar_chart, pie_chart, calendar
    global document_smiley, document_clock, document_plus
    global book_question, table, percent
    global swap, refresh, clipboard_text, globe, sum_, securities
    global password, document_import

    QDir.addSearchPath(
        "icons_32",
        str(constants.app_root_path / "resources/icons/icons-32"),
    )
    QDir.addSearchPath(
        "icons_custom",
        str(constants.app_root_path / "resources/icons/icons-custom"),
    )

    folder_open = QIcon("icons_32:folder-open.ico")
    folder_closed = QIcon("icons_32:folder.ico")
    security_account = QIcon("icons_32:bank.ico")
    cash_account = QIcon("icons_32:piggy-bank.ico")
    cash_account_empty = QIcon("icons_32:piggy-bank-empty.ico")
    select_all = QIcon("icons_custom:ui-check-boxes-checked.ico")
    unselect_all = QIcon("icons_custom:ui-check-boxes-unchecked.ico")
    select_cash_accounts = QIcon("icons_custom:piggy-bank-check.ico")
    select_security_accounts = QIcon("icons_custom:bank-check.ico")
    select_this = QIcon("icons_32:ui-check-box.ico")
    income = QIcon("icons_custom:coins-plus.ico")
    expense = QIcon("icons_custom:coins-minus.ico")
    refund = QIcon("icons_custom:coins-arrow-back.ico")
    cash_transfer = QIcon("icons_custom:coins-arrow.ico")
    buy = QIcon("icons_custom:certificate-plus.ico")
    sell = QIcon("icons_custom:certificate-minus.ico")
    security_transfer = QIcon("icons_custom:certificate-arrow.ico")
    payee = QIcon("icons_32:user-business.ico")
    split_attribute = QIcon("icons_32:arrow-split.ico")
    base_currency = QIcon("icons_32:star.ico")
    question = QIcon("icons_32:question.ico")
    disk = QIcon("icons_32:disk.ico")
    disk_warning = QIcon("icons_32:disk--exclamation.ico")
    disks = QIcon("icons_32:disks.ico")
    open_file = QIcon("icons_32:folder-open-document.ico")
    currency = QIcon("icons_custom:currency.ico")
    quit_ = QIcon("icons_32:door-open-out.ico")
    security = QIcon("icons_32:certificate.ico")
    category = QIcon("icons_custom:category.ico")
    tag = QIcon("icons_32:tag.ico")
    settings = QIcon("icons_32:gear.ico")
    about = QIcon("icons_32:information.ico")
    account_tree = QIcon("icons_32:folder-tree.ico")
    add_account_group = QIcon("icons_32:folder--plus.ico")
    edit_account_group = QIcon("icons_32:folder--pencil.ico")
    exchange_rate = QIcon("icons_custom:currency-arrow.ico")
    add_cash_account = QIcon("icons_custom:piggy-bank-plus.ico")
    edit_cash_account = QIcon("icons_custom:piggy-bank-pencil.ico")
    add_cash_transaction = QIcon("icons_custom:coins.ico")
    edit_cash_transaction = QIcon("icons_custom:coins-pencil.ico")
    add_category = QIcon("icons_custom:category-plus.ico")
    edit_category = QIcon("icons_custom:category-pencil.ico")
    add_currency = QIcon("icons_custom:currency-plus.ico")
    add_payee = QIcon("icons_custom:user-business-plus.ico")
    edit_payee = QIcon("icons_custom:user-business-pencil.ico")
    add_security_account = QIcon("icons_custom:bank-plus.ico")
    edit_security_account = QIcon("icons_32:bank--pencil.ico")
    add_security = QIcon("icons_custom:certificate-plus.ico")
    edit_security = QIcon("icons_custom:certificate-pencil.ico")
    set_security_price = QIcon("icons_32:chart-up.ico")
    magnifier = QIcon("icons_32:magnifier.ico")
    add_tag = QIcon("icons_32:tag--plus.ico")
    edit_tag = QIcon("icons_custom:tag-pencil.ico")
    remove_tag = QIcon("icons_32:tag--minus.ico")
    filter_ = QIcon("icons_32:funnel.ico")
    filter_warning = QIcon("icons_32:funnel--exclamation.ico")
    expand = QIcon("icons_custom:arrow-out.ico")
    expand_below = QIcon("icons_32:arrow-stop-270.ico")
    collapse = QIcon("icons_32:arrow-in.ico")
    add = QIcon("icons_32:plus.ico")
    edit = QIcon("icons_32:pencil.ico")
    remove = QIcon("icons_32:minus.ico")
    duplicate = QIcon("icons_32:document-copy.ico")
    hourglass = QIcon("icons_32:hourglass.ico")
    arrow_right = QIcon("icons_32:arrow.ico")
    arrow_left = QIcon("icons_32:arrow-180.ico")
    home = QIcon("icons_32:home.ico")
    bar_chart = QIcon("icons_32:chart.ico")
    pie_chart = QIcon("icons_32:chart-pie.ico")
    calendar = QIcon("icons_32:calendar.ico")
    document_smiley = QIcon("icons_32:document-smiley.ico")
    document_clock = QIcon("icons_32:document-clock.ico")
    document_plus = QIcon("icons_32:document--plus.ico")
    book_question = QIcon("icons_32:book-question.ico")
    table = QIcon("icons_32:table.ico")
    percent = (
        QIcon("icons_custom:percent_dark_mode.ico")
        if colors.color_scheme == Qt.ColorScheme.Dark
        else QIcon("icons_custom:percent_light_mode.ico")
    )
    swap = QIcon("icons_32:arrow-switch.ico")
    refresh = QIcon("icons_32:arrow-circle-double.ico")
    clipboard_text = QIcon("icons_32:clipboard-text.ico")
    globe = QIcon("icons_32:globe-green.ico")
    sum_ = (
        QIcon("icons_custom:sum_dark_mode.ico")
        if colors.color_scheme == Qt.ColorScheme.Dark
        else QIcon("icons_custom:sum_light_mode.ico")
    )
    dividend = QIcon("icons_custom:certificate-coin.ico")
    securities = QIcon("icons_custom:certificates.ico")
    password = QIcon("icons_32:ui-text-field-password.ico")
    document_import = QIcon("icons_32:document-import.ico")
