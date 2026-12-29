from collections.abc import Callable
from datetime import date as dt_date
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from spendwise.models import Category, Transaction
from spendwise.services.alert_service import AlertService, format_alert_message
from spendwise.services.budget_service import BudgetService
from spendwise.services.category_service import CategoryService
from spendwise.services.export_service import ExportService
from spendwise.services.transaction_service import TransactionService, format_minor_amount
from spendwise.ui.date_picker import DatePickerPopup


class TransactionView(ctk.CTkFrame):
    def __init__(
        self,
        master: ctk.CTk | ctk.CTkFrame,
        transaction_service: TransactionService,
        category_service: CategoryService,
        export_service: ExportService | None = None,
        budget_service: BudgetService | None = None,
        alert_service: AlertService | None = None,
        profile_name: str = "Default",
        on_changed: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master)
        self._tx_service = transaction_service
        self._cat_service = category_service
        self._export_service = export_service
        self._budget_service = budget_service
        self._alert_service = alert_service
        self._profile_name = profile_name
        self._on_changed = on_changed
        self._categories_by_name: dict[str, Category] = {}
        self._categories_by_id: dict[int, Category] = {}
        self._editing_id: int | None = None
        self._pending_attachment_source: Path | None = None
        self._current_attachment_rel: str | None = None
        self._suggested_category: str | None = None

        self._build_ui()
        self.refresh_all()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        summary_frame = ctk.CTkFrame(self)
        summary_frame.grid(row=0, column=0, padx=16, pady=(12, 6), sticky="ew")
        summary_frame.grid_columnconfigure((0, 1, 2), weight=1)

        self._income_label = ctk.CTkLabel(
            summary_frame,
            text="Income: 0.00 RON",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#2ecc71",
        )
        self._income_label.grid(row=0, column=0, padx=12, pady=10)

        self._expense_label = ctk.CTkLabel(
            summary_frame,
            text="Expenses: 0.00 RON",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#e74c3c",
        )
        self._expense_label.grid(row=0, column=1, padx=12, pady=10)

        self._balance_label = ctk.CTkLabel(
            summary_frame,
            text="Balance: 0.00 RON",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._balance_label.grid(row=0, column=2, padx=12, pady=10)

        form_frame = ctk.CTkFrame(self)
        form_frame.grid(row=1, column=0, padx=16, pady=6, sticky="ew")
        form_frame.grid_columnconfigure(1, weight=1)
        form_frame.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(form_frame, text="Type:").grid(
            row=0, column=0, padx=(12, 6), pady=6, sticky="w"
        )
        self._type_menu = ctk.CTkOptionMenu(
            form_frame,
            values=["expense", "income"],
            width=120,
        )
        self._type_menu.set("expense")
        self._type_menu.grid(row=0, column=1, padx=6, pady=6, sticky="w")

        ctk.CTkLabel(form_frame, text="Amount (RON):").grid(
            row=0, column=2, padx=(12, 6), pady=6, sticky="w"
        )
        self._amount_entry = ctk.CTkEntry(form_frame, placeholder_text="e.g. 45.50")
        self._amount_entry.grid(row=0, column=3, padx=(6, 12), pady=6, sticky="ew")

        ctk.CTkLabel(form_frame, text="Date:").grid(
            row=1, column=0, padx=(12, 6), pady=6, sticky="w"
        )
        date_box = ctk.CTkFrame(form_frame, fg_color="transparent")
        date_box.grid(row=1, column=1, padx=6, pady=6, sticky="ew")
        date_box.grid_columnconfigure(0, weight=1)

        self._date_entry = ctk.CTkEntry(date_box)
        self._date_entry.insert(0, dt_date.today().isoformat())
        self._date_entry.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            date_box,
            text="Pick",
            width=60,
            command=lambda: self._open_date_picker(self._date_entry),
        ).grid(row=0, column=1)

        ctk.CTkLabel(form_frame, text="Category:").grid(
            row=1, column=2, padx=(12, 6), pady=6, sticky="w"
        )
        self._category_menu = ctk.CTkOptionMenu(form_frame, values=["Other"])
        self._category_menu.grid(row=1, column=3, padx=(6, 12), pady=6, sticky="ew")

        ctk.CTkLabel(form_frame, text="Note:").grid(
            row=2, column=0, padx=(12, 6), pady=6, sticky="w"
        )
        self._note_entry = ctk.CTkEntry(form_frame, placeholder_text="Optional description")
        self._note_entry.grid(row=2, column=1, columnspan=2, padx=6, pady=6, sticky="ew")
        self._note_entry.bind("<KeyRelease>", lambda _: self._update_category_suggestion())

        suggest_box = ctk.CTkFrame(form_frame, fg_color="transparent")
        suggest_box.grid(row=2, column=3, padx=(6, 12), pady=6, sticky="ew")
        suggest_box.grid_columnconfigure(0, weight=1)

        self._suggestion_label = ctk.CTkLabel(
            suggest_box,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="#3498db",
        )
        self._suggestion_label.grid(row=0, column=0, padx=(0, 6), sticky="e")

        self._apply_suggestion_btn = ctk.CTkButton(
            suggest_box,
            text="Apply",
            width=62,
            height=26,
            fg_color="#2980b9",
            hover_color="#1f618d",
            command=self._apply_suggested_category,
        )

        ctk.CTkLabel(form_frame, text="Attachment:").grid(
            row=3, column=0, padx=(12, 6), pady=(4, 8), sticky="w"
        )
        attach_box = ctk.CTkFrame(form_frame, fg_color="transparent")
        attach_box.grid(row=3, column=1, columnspan=2, padx=6, pady=(4, 8), sticky="ew")
        attach_box.grid_columnconfigure(2, weight=1)

        ctk.CTkButton(
            attach_box,
            text="Attach File",
            width=95,
            command=self._handle_pick_attachment,
        ).grid(row=0, column=0, padx=(0, 6))

        self._clear_attach_btn = ctk.CTkButton(
            attach_box,
            text="Remove",
            width=70,
            fg_color="gray40",
            command=self._clear_attachment,
        )

        self._attachment_label = ctk.CTkLabel(
            attach_box,
            text="No file attached",
            font=ctk.CTkFont(size=12),
            text_color="gray60",
        )
        self._attachment_label.grid(row=0, column=2, padx=6, sticky="w")

        btn_box = ctk.CTkFrame(form_frame, fg_color="transparent")
        btn_box.grid(row=3, column=3, padx=(6, 12), pady=(4, 8), sticky="e")

        self._submit_btn = ctk.CTkButton(
            btn_box,
            text="Add Transaction",
            width=130,
            command=self._handle_submit,
        )
        self._submit_btn.grid(row=0, column=0, padx=4)

        self._cancel_btn = ctk.CTkButton(
            btn_box,
            text="Cancel",
            width=75,
            fg_color="gray40",
            command=self._reset_form,
        )

        filter_frame = ctk.CTkFrame(self)
        filter_frame.grid(row=2, column=0, padx=16, pady=(4, 4), sticky="ew")
        filter_frame.grid_columnconfigure(1, weight=1)
        filter_frame.grid_columnconfigure(4, weight=1)

        ctk.CTkLabel(filter_frame, text="Search:").grid(
            row=0, column=0, padx=(12, 6), pady=(8, 4), sticky="w"
        )
        self._search_entry = ctk.CTkEntry(
            filter_frame,
            placeholder_text="Search note or category...",
        )
        self._search_entry.grid(row=0, column=1, columnspan=2, padx=4, pady=(8, 4), sticky="ew")
        self._search_entry.bind("<Return>", lambda _: self._apply_filters())

        ctk.CTkLabel(filter_frame, text="Category:").grid(
            row=0, column=3, padx=(8, 6), pady=(8, 4), sticky="w"
        )
        self._filter_category_menu = ctk.CTkOptionMenu(
            filter_frame,
            values=["All Categories"],
            command=lambda _: self._apply_filters(),
        )
        self._filter_category_menu.set("All Categories")
        self._filter_category_menu.grid(
            row=0, column=4, columnspan=2, padx=4, pady=(8, 4), sticky="ew"
        )

        filter_btns = ctk.CTkFrame(filter_frame, fg_color="transparent")
        filter_btns.grid(row=0, column=6, padx=(4, 12), pady=(8, 4), sticky="e")
        ctk.CTkButton(
            filter_btns,
            text="Filter",
            width=70,
            command=self._apply_filters,
        ).grid(row=0, column=0, padx=(0, 4))
        ctk.CTkButton(
            filter_btns,
            text="Clear",
            width=60,
            fg_color="gray40",
            command=self._clear_filters,
        ).grid(row=0, column=1)

        ctk.CTkLabel(filter_frame, text="From:").grid(
            row=1, column=0, padx=(12, 6), pady=(4, 8), sticky="w"
        )
        self._filter_from_entry = ctk.CTkEntry(filter_frame, placeholder_text="YYYY-MM-DD")
        self._filter_from_entry.grid(row=1, column=1, padx=4, pady=(4, 8), sticky="ew")
        self._filter_from_entry.bind("<Return>", lambda _: self._apply_filters())
        ctk.CTkButton(
            filter_frame,
            text="Pick",
            width=55,
            command=lambda: self._open_date_picker(
                self._filter_from_entry,
                on_picked=self._apply_filters,
            ),
        ).grid(row=1, column=2, padx=(2, 8), pady=(4, 8))

        ctk.CTkLabel(filter_frame, text="To:").grid(
            row=1, column=3, padx=(8, 6), pady=(4, 8), sticky="w"
        )
        self._filter_to_entry = ctk.CTkEntry(filter_frame, placeholder_text="YYYY-MM-DD")
        self._filter_to_entry.grid(row=1, column=4, padx=4, pady=(4, 8), sticky="ew")
        self._filter_to_entry.bind("<Return>", lambda _: self._apply_filters())
        ctk.CTkButton(
            filter_frame,
            text="Pick",
            width=55,
            command=lambda: self._open_date_picker(
                self._filter_to_entry,
                on_picked=self._apply_filters,
            ),
        ).grid(row=1, column=5, padx=(2, 8), pady=(4, 8))

        self._export_btn = ctk.CTkButton(
            filter_frame,
            text="Export CSV",
            width=134,
            command=self._handle_export_csv,
            state="normal" if self._export_service is not None else "disabled",
        )
        self._export_btn.grid(row=1, column=6, padx=(4, 12), pady=(4, 8), sticky="e")

        self._status_label = ctk.CTkLabel(self, text="", text_color="tomato")
        self._status_label.grid(row=3, column=0, padx=16, pady=(0, 4), sticky="w")

        self._list_frame = ctk.CTkScrollableFrame(self, label_text="Transactions")
        self._list_frame.grid(row=4, column=0, padx=16, pady=(4, 12), sticky="nsew")
        self._list_frame.grid_columnconfigure(0, weight=1)

    def _display_attachment_name(self, rel_name: str) -> str:
        if "_" in rel_name:
            prefix, rest = rel_name.split("_", 1)
            if len(prefix) == 32:
                return rest
        return rel_name

    def _update_attachment_display(self) -> None:
        if self._pending_attachment_source is not None:
            self._attachment_label.configure(
                text=self._pending_attachment_source.name,
                text_color=("gray10", "gray90"),
            )
            self._clear_attach_btn.grid(row=0, column=1, padx=(0, 6))
        elif self._current_attachment_rel is not None:
            self._attachment_label.configure(
                text=self._display_attachment_name(self._current_attachment_rel),
                text_color=("gray10", "gray90"),
            )
            self._clear_attach_btn.grid(row=0, column=1, padx=(0, 6))
        else:
            self._attachment_label.configure(text="No file attached", text_color="gray60")
            self._clear_attach_btn.grid_forget()

    def _handle_pick_attachment(self) -> None:
        chosen = filedialog.askopenfilename(
            parent=self.winfo_toplevel(),
            title="Select Receipt or Attachment",
        )
        if not chosen:
            return
        self._pending_attachment_source = Path(chosen)
        self._update_attachment_display()

    def _clear_attachment(self) -> None:
        self._pending_attachment_source = None
        self._current_attachment_rel = None
        self._update_attachment_display()

    def _handle_open_attachment(self, relative_path: str) -> None:
        try:
            self._tx_service.open_attachment(relative_path)
            self._status_label.configure(text="")
        except (ValueError, OSError) as exc:
            self._status_label.configure(text=str(exc), text_color="tomato")

    def _open_date_picker(
        self,
        target_entry: ctk.CTkEntry,
        on_picked: Callable[[], None] | None = None,
    ) -> None:
        raw = target_entry.get().strip()
        try:
            current = dt_date.fromisoformat(raw)
        except ValueError:
            current = dt_date.today()

        def _handle_pick(iso_date: str) -> None:
            self._set_entry_date(target_entry, iso_date)
            if on_picked is not None:
                on_picked()

        DatePickerPopup(self, initial_date=current, on_select=_handle_pick)

    def _set_entry_date(self, target_entry: ctk.CTkEntry, iso_date: str) -> None:
        target_entry.delete(0, "end")
        target_entry.insert(0, iso_date)

    def _get_filter_params(self) -> tuple[str | None, str | None, int | None, str | None]:
        start_date = self._filter_from_entry.get().strip() or None
        end_date = self._filter_to_entry.get().strip() or None
        text = self._search_entry.get().strip() or None
        cat_name = self._filter_category_menu.get()
        category_id: int | None = None
        if cat_name != "All Categories":
            cat = self._categories_by_name.get(cat_name)
            category_id = cat.id if cat is not None else None
        return start_date, end_date, category_id, text

    def _apply_filters(self) -> None:
        self._status_label.configure(text="")
        self._refresh_list()

    def _clear_filters(self) -> None:
        self._search_entry.delete(0, "end")
        self._filter_from_entry.delete(0, "end")
        self._filter_to_entry.delete(0, "end")
        self._filter_category_menu.set("All Categories")
        self._status_label.configure(text="")
        self._refresh_list()

    def _handle_export_csv(self) -> None:
        if self._export_service is None:
            return

        start_date = self._filter_from_entry.get().strip() or None
        end_date = self._filter_to_entry.get().strip() or None
        default_filename = f"SpendWise_Transactions_{self._profile_name}.csv"

        chosen_path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Export Transactions to CSV",
            defaultextension=".csv",
            initialfile=default_filename,
            filetypes=[("CSV files", "*.csv")],
        )
        if not chosen_path:
            return

        try:
            count = self._export_service.export_to_csv(
                output_path=Path(chosen_path),
                start_date=start_date,
                end_date=end_date,
            )
            self._status_label.configure(
                text=f"Exported {count} transactions to {Path(chosen_path).name}",
                text_color="#2ecc71",
            )
        except (ValueError, OSError) as exc:
            self._status_label.configure(text=str(exc), text_color="tomato")

    def refresh_all(self) -> None:
        self._refresh_category_options()
        self._refresh_summary()
        self._refresh_list()

    def _refresh_category_options(self) -> None:
        categories = self._cat_service.list_categories()
        self._categories_by_name = {c.name: c for c in categories}
        self._categories_by_id = {c.id: c for c in categories if c.id is not None}
        names = list(self._categories_by_name.keys())
        if names:
            current = self._category_menu.get()
            self._category_menu.configure(values=names)
            self._category_menu.set(current if current in self._categories_by_name else names[0])

        filter_options = ["All Categories", *names]
        current_filter = self._filter_category_menu.get()
        self._filter_category_menu.configure(values=filter_options)
        if current_filter not in filter_options:
            self._filter_category_menu.set("All Categories")

    def _refresh_summary(self) -> None:
        summary = self._tx_service.get_summary()
        self._income_label.configure(text=f"Income: {format_minor_amount(summary['income'])} RON")
        self._expense_label.configure(
            text=f"Expenses: {format_minor_amount(summary['expense'])} RON"
        )
        self._balance_label.configure(
            text=f"Balance: {format_minor_amount(summary['balance'])} RON"
        )

    def _refresh_list(self) -> None:
        for child in self._list_frame.winfo_children():
            child.destroy()

        start_date, end_date, category_id, text = self._get_filter_params()
        has_active_filter = any(v is not None for v in (start_date, end_date, category_id, text))

        try:
            transactions = self._tx_service.search_transactions(
                start_date=start_date,
                end_date=end_date,
                category_id=category_id,
                text=text,
            )
        except ValueError as exc:
            self._status_label.configure(text=str(exc), text_color="tomato")
            return

        if has_active_filter:
            self._list_frame.configure(label_text=f"Transactions ({len(transactions)} matching)")
        else:
            self._list_frame.configure(label_text=f"Transactions ({len(transactions)})")

        if not transactions:
            empty_msg = (
                "No matching transactions found."
                if has_active_filter
                else "No transactions recorded yet."
            )
            ctk.CTkLabel(
                self._list_frame,
                text=empty_msg,
            ).grid(row=0, column=0, padx=12, pady=12, sticky="w")
            return

        for idx, tx in enumerate(transactions):
            row = ctk.CTkFrame(self._list_frame)
            row.grid(row=idx, column=0, padx=6, pady=4, sticky="ew")
            row.grid_columnconfigure(0, weight=1)

            cat_name = (
                self._categories_by_id[tx.category_id].name
                if tx.category_id in self._categories_by_id
                else "Uncategorized"
            )
            sign = "+" if tx.type == "income" else "-"
            amount_str = f"{sign}{format_minor_amount(tx.amount)} RON"
            note_part = f" — {tx.note}" if tx.note else ""
            summary_text = f"{tx.date}  |  [{cat_name}]  {amount_str}{note_part}"

            ctk.CTkLabel(
                row,
                text=summary_text,
                font=ctk.CTkFont(size=13),
            ).grid(row=0, column=0, padx=12, pady=8, sticky="w")

            next_col = 1
            if tx.attachment_path:
                ctk.CTkButton(
                    row,
                    text="Receipt",
                    width=70,
                    fg_color="#2980b9",
                    hover_color="#1f618d",
                    command=lambda rel=tx.attachment_path: self._handle_open_attachment(rel),
                ).grid(row=0, column=next_col, padx=4, pady=6)
                next_col += 1

            if tx.id is not None:
                ctk.CTkButton(
                    row,
                    text="Edit",
                    width=65,
                    command=lambda item=tx: self._start_edit(item),
                ).grid(row=0, column=next_col, padx=4, pady=6)

                ctk.CTkButton(
                    row,
                    text="Delete",
                    width=65,
                    fg_color="firebrick",
                    hover_color="darkred",
                    command=lambda tid=tx.id: self._handle_delete(tid),
                ).grid(row=0, column=next_col + 1, padx=(4, 10), pady=6)

    def _update_category_suggestion(self) -> None:
        note_text = self._note_entry.get()
        suggestion = self._tx_service.suggest_category(note_text)
        if suggestion is None:
            self._clear_suggestion()
            return
        cat_name, confidence = suggestion
        if cat_name not in self._categories_by_name:
            self._clear_suggestion()
            return
        self._suggested_category = cat_name
        pct = int(round(confidence * 100))
        self._suggestion_label.configure(text=f"Suggested: {cat_name} ({pct}%)")
        self._apply_suggestion_btn.grid(row=0, column=1)

    def _apply_suggested_category(self) -> None:
        if (
            self._suggested_category is not None
            and self._suggested_category in self._categories_by_name
        ):
            self._category_menu.set(self._suggested_category)

    def _clear_suggestion(self) -> None:
        self._suggested_category = None
        self._suggestion_label.configure(text="")
        self._apply_suggestion_btn.grid_forget()

    def _start_edit(self, tx: Transaction) -> None:
        self._editing_id = tx.id
        self._type_menu.set(tx.type)
        self._amount_entry.delete(0, "end")
        self._amount_entry.insert(0, format_minor_amount(tx.amount))
        self._date_entry.delete(0, "end")
        self._date_entry.insert(0, tx.date)

        if tx.category_id in self._categories_by_id:
            self._category_menu.set(self._categories_by_id[tx.category_id].name)

        self._note_entry.delete(0, "end")
        if tx.note:
            self._note_entry.insert(0, tx.note)

        self._pending_attachment_source = None
        self._current_attachment_rel = tx.attachment_path
        self._update_attachment_display()
        self._clear_suggestion()

        self._submit_btn.configure(text="Save Changes")
        self._cancel_btn.grid(row=0, column=1, padx=4)
        self._status_label.configure(text="")

    def _reset_form(self) -> None:
        self._editing_id = None
        self._type_menu.set("expense")
        self._amount_entry.delete(0, "end")
        self._date_entry.delete(0, "end")
        self._date_entry.insert(0, dt_date.today().isoformat())
        self._note_entry.delete(0, "end")
        self._pending_attachment_source = None
        self._current_attachment_rel = None
        self._update_attachment_display()
        self._clear_suggestion()
        self._submit_btn.configure(text="Add Transaction")
        self._cancel_btn.grid_forget()
        self._status_label.configure(text="")

    def _handle_submit(self) -> None:
        tx_type = self._type_menu.get()
        amount_str = self._amount_entry.get()
        date_str = self._date_entry.get()
        cat_name = self._category_menu.get()
        category = self._categories_by_name.get(cat_name)
        category_id = category.id if category else None
        note = self._note_entry.get()

        try:
            previous_spent: int | None = None
            if (
                tx_type == "expense"
                and category_id is not None
                and self._budget_service is not None
            ):
                try:
                    dt_date.fromisoformat(date_str.strip())
                    previous_spent = self._budget_service.get_month_spending_for_category(
                        category_id,
                        date_str.strip()[:7],
                    )
                except ValueError:
                    previous_spent = None

            attachment_rel = self._current_attachment_rel
            if self._pending_attachment_source is not None:
                attachment_rel = self._tx_service.save_attachment(self._pending_attachment_source)

            if self._editing_id is None:
                saved_tx = self._tx_service.add_transaction(
                    date=date_str,
                    amount=amount_str,
                    tx_type=tx_type,
                    category_id=category_id,
                    note=note,
                    attachment_path=attachment_rel,
                )
            else:
                saved_tx = self._tx_service.update_transaction(
                    transaction_id=self._editing_id,
                    date=date_str,
                    amount=amount_str,
                    tx_type=tx_type,
                    category_id=category_id,
                    note=note,
                    attachment_path=attachment_rel,
                )
            self._reset_form()
            self.refresh_all()
            if self._on_changed is not None:
                self._on_changed()

            if self._alert_service is not None:
                alert = self._alert_service.evaluate_transaction(
                    saved_tx,
                    previous_spent=previous_spent,
                )
                if alert is not None:
                    alert_msg = format_alert_message(alert)
                    alert_color = "#e74c3c" if alert.level == 100 else "#f39c12"
                    self._status_label.configure(text=alert_msg, text_color=alert_color)
                    title = (
                        "Budget Exceeded (100%)" if alert.level == 100 else "Budget Warning (80%)"
                    )
                    messagebox.showwarning(title, alert_msg, parent=self.winfo_toplevel())
        except (ValueError, OSError) as exc:
            self._status_label.configure(text=str(exc), text_color="tomato")

    def _handle_delete(self, transaction_id: int) -> None:
        try:
            deleted_tx = self._tx_service.get_transaction(transaction_id)
            self._tx_service.delete_transaction(transaction_id)
            if self._editing_id == transaction_id:
                self._reset_form()
            self._status_label.configure(text="")
            if (
                self._alert_service is not None
                and deleted_tx.type == "expense"
                and deleted_tx.category_id is not None
            ):
                self._alert_service.check_alert(
                    deleted_tx.category_id,
                    deleted_tx.date[:7],
                    send_notification=False,
                )
            self.refresh_all()
            if self._on_changed is not None:
                self._on_changed()
        except ValueError as exc:
            self._status_label.configure(text=str(exc), text_color="tomato")
