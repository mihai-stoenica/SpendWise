from collections.abc import Callable
from typing import Literal

from spendwise.models import BudgetAlert, Transaction
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.services.budget_service import BudgetService
from spendwise.services.transaction_service import format_minor_amount

WARNING_THRESHOLD = 0.8
LIMIT_THRESHOLD = 1.0


def _level_for_ratio(ratio: float) -> Literal[0, 80, 100]:
    if ratio >= LIMIT_THRESHOLD:
        return 100
    if ratio >= WARNING_THRESHOLD:
        return 80
    return 0


def send_desktop_notification(title: str, message: str) -> bool:
    try:
        from plyer import notification

        notification.notify(
            title=title,
            message=message,
            app_name="SpendWise",
            timeout=5,
        )
        return True
    except Exception:
        return False


def format_alert_message(alert: BudgetAlert) -> str:
    spent_str = format_minor_amount(alert.spent)
    limit_str = format_minor_amount(alert.monthly_amount)
    pct = int(round((alert.spent / alert.monthly_amount) * 100))
    prefix = "Budget reached 100%" if alert.level == 100 else "Budget reached 80%"
    return f"{prefix} for {alert.category_name}: {spent_str} / {limit_str} RON ({pct}%)"


class AlertService:
    def __init__(
        self,
        budget_service: BudgetService,
        category_repo: CategoryRepository | None = None,
        notifier: Callable[[str, str], bool] | None = None,
    ) -> None:
        self._budget_service = budget_service
        self._category_repo = category_repo
        self._notifier = notifier if notifier is not None else send_desktop_notification
        self._notified_levels: dict[tuple[int, str], int] = {}

    def _resolve_category_name(self, category_id: int) -> str:
        if self._category_repo is not None:
            cat = self._category_repo.get_by_id(category_id)
            if cat is not None:
                return cat.name
        return f"Category #{category_id}"

    def notify_desktop(self, alert: BudgetAlert) -> bool:
        title = "SpendWise Budget Exceeded" if alert.level == 100 else "SpendWise Budget Warning"
        message = format_alert_message(alert)
        try:
            return bool(self._notifier(title, message))
        except Exception:
            return False

    def check_alert(
        self,
        category_id: int,
        month: str,
        previous_spent: int | None = None,
        send_notification: bool = True,
    ) -> BudgetAlert | None:
        budget = self._budget_service.get_budget(category_id)
        if budget is None:
            return None

        spent = self._budget_service.get_month_spending_for_category(category_id, month)
        current_level = _level_for_ratio(spent / budget.monthly_amount)

        key = (category_id, month)
        recorded_level = self._notified_levels.get(key, 0)
        prior_level = recorded_level
        if previous_spent is not None:
            prev_ratio_level = _level_for_ratio(previous_spent / budget.monthly_amount)
            prior_level = max(prior_level, prev_ratio_level)

        if current_level <= prior_level:
            if current_level < recorded_level:
                self._notified_levels[key] = current_level
            return None

        self._notified_levels[key] = current_level
        alert_level: Literal[80, 100] = 100 if current_level == 100 else 80
        alert = BudgetAlert(
            category_id=category_id,
            category_name=self._resolve_category_name(category_id),
            level=alert_level,
            spent=spent,
            monthly_amount=budget.monthly_amount,
        )
        if send_notification:
            self.notify_desktop(alert)
        return alert

    def evaluate_transaction(
        self,
        transaction: Transaction,
        previous_spent: int | None = None,
        send_notification: bool = True,
    ) -> BudgetAlert | None:
        if transaction.type != "expense" or transaction.category_id is None:
            return None
        return self.check_alert(
            category_id=transaction.category_id,
            month=transaction.date[:7],
            previous_spent=previous_spent,
            send_notification=send_notification,
        )

    def reset(self) -> None:
        self._notified_levels.clear()
