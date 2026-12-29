from collections.abc import Callable
from datetime import date as dt_date

import customtkinter as ctk

from spendwise.models import Category
from spendwise.services.budget_service import BudgetProgress, BudgetService
from spendwise.services.category_service import CategoryService
from spendwise.services.transaction_service import TransactionService, format_minor_amount


class BudgetView(ctk.CTkFrame):
    def __init__(
        self,
        master: ctk.CTk | ctk.CTkFrame,
        budget_service: BudgetService,
        category_service: CategoryService,
        transaction_service: TransactionService,
        on_changed: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._budget_service = budget_service
        self._cat_service = category_service
        self._tx_service = transaction_service
        self._on_changed = on_changed
        self._categories_by_name: dict[str, Category] = {}

        self._build_ui()
        self.refresh_all()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top_frame = ctk.CTkFrame(self)
        top_frame.grid(row=0, column=0, padx=16, pady=(12, 6), sticky="ew")
        top_frame.grid_columnconfigure(1, weight=1)
        top_frame.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(top_frame, text="Category:").grid(
            row=0, column=0, padx=(12, 6), pady=10, sticky="w"
        )
        self._category_menu = ctk.CTkOptionMenu(top_frame, values=["Other"])
        self._category_menu.grid(row=0, column=1, padx=6, pady=10, sticky="ew")

        ctk.CTkLabel(top_frame, text="Monthly Budget (RON):").grid(
            row=0, column=2, padx=(12, 6), pady=10, sticky="w"
        )
        self._amount_entry = ctk.CTkEntry(top_frame, placeholder_text="e.g. 1000.00")
        self._amount_entry.grid(row=0, column=3, padx=6, pady=10, sticky="ew")

        ctk.CTkButton(
            top_frame,
            text="Save Budget",
            width=120,
            command=self._handle_save,
        ).grid(row=0, column=4, padx=(6, 12), pady=10)

        ctk.CTkLabel(top_frame, text="View Month:").grid(
            row=1, column=0, padx=(12, 6), pady=(0, 10), sticky="w"
        )
        current_month = dt_date.today().strftime("%Y-%m")
        self._month_menu = ctk.CTkOptionMenu(
            top_frame,
            values=[current_month],
            width=140,
            command=lambda _: self._refresh_list(),
        )
        self._month_menu.set(current_month)
        self._month_menu.grid(row=1, column=1, padx=6, pady=(0, 10), sticky="w")

        self._status_label = ctk.CTkLabel(self, text="", text_color="tomato")
        self._status_label.grid(row=1, column=0, padx=16, pady=(0, 4), sticky="w")

        self._list_frame = ctk.CTkScrollableFrame(self, label_text="Monthly Budgets")
        self._list_frame.grid(row=2, column=0, padx=16, pady=(4, 12), sticky="nsew")
        self._list_frame.grid_columnconfigure(0, weight=1)

    def refresh_all(self) -> None:
        self._refresh_category_options()
        self._refresh_month_options()
        self._refresh_list()

    def _refresh_category_options(self) -> None:
        categories = self._cat_service.list_categories()
        self._categories_by_name = {c.name: c for c in categories}
        names = list(self._categories_by_name.keys())
        if names:
            current = self._category_menu.get()
            self._category_menu.configure(values=names)
            self._category_menu.set(current if current in self._categories_by_name else names[0])

    def _refresh_month_options(self) -> None:
        today_month = dt_date.today().strftime("%Y-%m")
        available = self._tx_service.get_available_months()
        months = sorted({today_month, *available}, reverse=True)
        current = self._month_menu.get()
        self._month_menu.configure(values=months)
        if current not in months:
            self._month_menu.set(months[0])

    def _refresh_list(self) -> None:
        for child in self._list_frame.winfo_children():
            child.destroy()

        selected_month = self._month_menu.get()
        progress_items = self._budget_service.get_budget_progress(selected_month)
        if not progress_items:
            ctk.CTkLabel(
                self._list_frame,
                text="No monthly budgets set yet.",
            ).grid(row=0, column=0, padx=12, pady=12, sticky="w")
            return

        for idx, item in enumerate(progress_items):
            self._render_budget_row(idx, item)

    def _render_budget_row(self, idx: int, item: BudgetProgress) -> None:
        row = ctk.CTkFrame(self._list_frame)
        row.grid(row=idx, column=0, padx=6, pady=5, sticky="ew")
        row.grid_columnconfigure(0, weight=1)

        pct = int(round(item.ratio * 100))
        spent_str = format_minor_amount(item.spent)
        limit_str = format_minor_amount(item.monthly_amount)
        status_tag = ""
        bar_color = "#2ecc71"
        if item.ratio >= 1.0:
            bar_color = "#e74c3c"
            status_tag = "  [100% LIMIT REACHED]"
        elif item.ratio >= 0.8:
            bar_color = "#f39c12"
            status_tag = "  [80% WARNING]"

        label_text = f"{item.category_name}:  {spent_str} / {limit_str} RON  ({pct}%){status_tag}"

        ctk.CTkLabel(
            row,
            text=label_text,
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, padx=12, pady=(8, 4), sticky="w")

        ctk.CTkButton(
            row,
            text="Edit",
            width=65,
            command=lambda entry=item: self._start_edit(entry),
        ).grid(row=0, column=1, rowspan=2, padx=4, pady=8)

        ctk.CTkButton(
            row,
            text="Delete",
            width=65,
            fg_color="firebrick",
            hover_color="darkred",
            command=lambda cid=item.budget.category_id: self._handle_delete(cid),
        ).grid(row=0, column=2, rowspan=2, padx=(4, 10), pady=8)

        bar = ctk.CTkProgressBar(row, progress_color=bar_color)
        bar.set(min(item.ratio, 1.0))
        bar.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="ew")

    def _start_edit(self, item: BudgetProgress) -> None:
        if item.category_name in self._categories_by_name:
            self._category_menu.set(item.category_name)
        self._amount_entry.delete(0, "end")
        self._amount_entry.insert(0, format_minor_amount(item.monthly_amount))
        self._status_label.configure(text="")

    def _handle_save(self) -> None:
        cat_name = self._category_menu.get()
        category = self._categories_by_name.get(cat_name)
        if category is None or category.id is None:
            self._status_label.configure(
                text="Please select a valid category.", text_color="tomato"
            )
            return

        amount_str = self._amount_entry.get()
        try:
            self._budget_service.set_budget(category_id=category.id, monthly_amount=amount_str)
            self._amount_entry.delete(0, "end")
            self._status_label.configure(
                text=f"Saved budget for {category.name}.",
                text_color="#2ecc71",
            )
            self.refresh_all()
            if self._on_changed is not None:
                self._on_changed()
        except ValueError as exc:
            self._status_label.configure(text=str(exc), text_color="tomato")

    def _handle_delete(self, category_id: int) -> None:
        try:
            self._budget_service.delete_budget(category_id)
            self._status_label.configure(text="")
            self.refresh_all()
            if self._on_changed is not None:
                self._on_changed()
        except ValueError as exc:
            self._status_label.configure(text=str(exc), text_color="tomato")
