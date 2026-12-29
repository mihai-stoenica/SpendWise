import customtkinter as ctk

from spendwise.services.forecast_service import CategoryForecastComparison, ForecastService
from spendwise.services.transaction_service import format_minor_amount


class ForecastView(ctk.CTkFrame):
    def __init__(
        self,
        master: ctk.CTk | ctk.CTkFrame,
        forecast_service: ForecastService,
    ) -> None:
        super().__init__(master)
        self._service = forecast_service

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        summary_card = ctk.CTkFrame(self)
        summary_card.grid(row=0, column=0, padx=16, pady=(12, 6), sticky="ew")
        summary_card.grid_columnconfigure(0, weight=1)

        self._title_label = ctk.CTkLabel(
            summary_card,
            text="Next Month Spending Forecast",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self._title_label.grid(row=0, column=0, padx=14, pady=(12, 4), sticky="w")

        ctk.CTkButton(
            summary_card,
            text="Refresh Forecast",
            width=140,
            command=self.refresh,
        ).grid(row=0, column=1, rowspan=2, padx=14, pady=12)

        self._totals_label = ctk.CTkLabel(
            summary_card,
            text="Predicted Total: 0.00 RON",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._totals_label.grid(row=1, column=0, padx=14, pady=(0, 12), sticky="w")

        self._confidence_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self._confidence_label.grid(row=1, column=0, padx=18, pady=(2, 6), sticky="w")

        self._list_frame = ctk.CTkScrollableFrame(
            self,
            label_text="Per-Category Forecast vs. Budget",
        )
        self._list_frame.grid(row=2, column=0, padx=16, pady=(4, 12), sticky="nsew")
        self._list_frame.grid_columnconfigure(0, weight=1)

    def refresh(self) -> None:
        summary = self._service.get_forecast_summary()

        self._title_label.configure(text=f"Spending Forecast for {summary.next_month}")
        total_pred = format_minor_amount(summary.total_forecast)
        if summary.total_budget > 0:
            total_bud = format_minor_amount(summary.total_budget)
            self._totals_label.configure(
                text=f"Predicted Total: {total_pred} RON   |   Total Budgeted: {total_bud} RON"
            )
        else:
            self._totals_label.configure(text=f"Predicted Total: {total_pred} RON")

        if summary.months_of_data == 0:
            self._confidence_label.configure(
                text="Low confidence — no expense history yet.",
                text_color="#f39c12",
            )
        elif summary.low_confidence:
            self._confidence_label.configure(
                text=(
                    f"Low confidence — based on {summary.months_of_data} month(s) of data "
                    "(average fallback; need at least 3 months for trend)."
                ),
                text_color="#f39c12",
            )
        else:
            self._confidence_label.configure(
                text=(
                    f"Linear regression forecast based on {summary.months_of_data} months of data."
                ),
                text_color="#2ecc71",
            )

        for child in self._list_frame.winfo_children():
            child.destroy()

        if not summary.comparisons:
            ctk.CTkLabel(
                self._list_frame,
                text="Add some expense transactions to see next-month predictions.",
            ).grid(row=0, column=0, padx=12, pady=12, sticky="w")
            return

        for idx, item in enumerate(summary.comparisons):
            self._render_row(idx, item)

    def _render_row(self, idx: int, item: CategoryForecastComparison) -> None:
        row = ctk.CTkFrame(self._list_frame)
        row.grid(row=idx, column=0, padx=6, pady=4, sticky="ew")
        row.grid_columnconfigure(0, weight=1)

        pred_str = format_minor_amount(item.predicted_amount)
        if item.budget_amount is not None and item.difference is not None:
            bud_str = format_minor_amount(item.budget_amount)
            if item.difference > 0:
                diff_str = f"+{format_minor_amount(item.difference)} RON over budget"
                status_color = "#e74c3c"
            else:
                diff_str = f"{format_minor_amount(abs(item.difference))} RON under budget"
                status_color = "#2ecc71"
            main_text = f"{item.category_name}:  predicted {pred_str} RON vs. budget {bud_str} RON"
            ctk.CTkLabel(
                row,
                text=main_text,
                font=ctk.CTkFont(size=13, weight="bold"),
            ).grid(row=0, column=0, padx=12, pady=8, sticky="w")
            ctk.CTkLabel(
                row,
                text=diff_str,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=status_color,
            ).grid(row=0, column=1, padx=12, pady=8, sticky="e")
        else:
            ctk.CTkLabel(
                row,
                text=f"{item.category_name}:  predicted {pred_str} RON",
                font=ctk.CTkFont(size=13),
            ).grid(row=0, column=0, padx=12, pady=8, sticky="w")
            ctk.CTkLabel(
                row,
                text="No budget set",
                font=ctk.CTkFont(size=12),
                text_color="gray60",
            ).grid(row=0, column=1, padx=12, pady=8, sticky="e")
