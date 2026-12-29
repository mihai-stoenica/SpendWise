import customtkinter as ctk

from spendwise.ml.categorizer import SklearnCategoryPredictor
from spendwise.ml.forecaster import SklearnSpendingForecaster
from spendwise.models import Profile
from spendwise.paths import (
    get_profile_attachments_dir,
    get_profile_db_path,
    get_profile_models_dir,
)
from spendwise.repositories.budget_repo import BudgetRepository
from spendwise.repositories.category_repo import CategoryRepository
from spendwise.repositories.transaction_repo import TransactionRepository
from spendwise.services.alert_service import AlertService
from spendwise.services.budget_service import BudgetService
from spendwise.services.category_service import CategoryService
from spendwise.services.export_service import ExportService
from spendwise.services.forecast_service import ForecastService
from spendwise.services.profile_service import ProfileService
from spendwise.services.report_service import ReportService
from spendwise.services.seed_service import seed_demo_transactions
from spendwise.services.transaction_service import TransactionService
from spendwise.ui.budget_view import BudgetView
from spendwise.ui.category_view import CategoryView
from spendwise.ui.dashboard_view import DashboardView
from spendwise.ui.forecast_view import ForecastView
from spendwise.ui.profile_view import ProfileView
from spendwise.ui.transaction_view import TransactionView


class SpendWiseApp(ctk.CTk):
    def __init__(self, profile_service: ProfileService | None = None) -> None:
        super().__init__()
        self._profile_service = profile_service or ProfileService()
        self._dashboard_view: DashboardView | None = None

        self.title("SpendWise")
        self.geometry("940x680")
        self.minsize(780, 560)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._active_frame: ctk.CTkFrame | None = None
        self.show_profile_view()

    def _clear_active_frame(self) -> None:
        self._dashboard_view = None
        if self._active_frame is not None:
            self._active_frame.destroy()
            self._active_frame = None

    def show_profile_view(self) -> None:
        self._clear_active_frame()
        view = ProfileView(
            self,
            profile_service=self._profile_service,
            on_authenticated=self._on_profile_authenticated,
        )
        view.grid(row=0, column=0, sticky="nsew")
        self._active_frame = view

    def _on_profile_authenticated(self, profile: Profile) -> None:
        ctk.set_appearance_mode(profile.theme)
        self.show_dashboard_shell(profile)

    def show_dashboard_shell(self, profile: Profile) -> None:
        self._clear_active_frame()
        shell = ctk.CTkFrame(self)
        shell.grid(row=0, column=0, sticky="nsew")
        shell.grid_columnconfigure(0, weight=1)
        shell.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(shell, height=52)
        header.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text=f"Active Profile: {profile.name}",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, padx=16, pady=12, sticky="w")

        base_dir = self._profile_service.profiles_dir.parent
        db_path = get_profile_db_path(profile.name, base_dir=base_dir)
        attachments_dir = get_profile_attachments_dir(profile.name, base_dir=base_dir)
        models_dir = get_profile_models_dir(profile.name, base_dir=base_dir)
        category_repo = CategoryRepository(db_path)
        transaction_repo = TransactionRepository(db_path)
        budget_repo = BudgetRepository(db_path)

        category_predictor = SklearnCategoryPredictor(
            model_path=models_dir / "categorizer.joblib",
        )
        category_service = CategoryService(category_repo)
        transaction_service = TransactionService(
            transaction_repo,
            category_repo=category_repo,
            attachments_dir=attachments_dir,
            category_predictor=category_predictor,
        )
        budget_service = BudgetService(
            budget_repo,
            category_repo=category_repo,
            transaction_repo=transaction_repo,
        )
        alert_service = AlertService(
            budget_service=budget_service,
            category_repo=category_repo,
        )
        export_service = ExportService(
            transaction_repo,
            category_repo=category_repo,
        )
        forecast_service = ForecastService(
            transaction_repo=transaction_repo,
            category_repo=category_repo,
            budget_repo=budget_repo,
            forecaster=SklearnSpendingForecaster(model_path=models_dir / "forecaster.joblib"),
        )
        report_service = ReportService(transaction_service)

        tabs = ctk.CTkTabview(shell)
        tabs.grid(row=1, column=0, padx=16, pady=(4, 16), sticky="nsew")
        tabs.add("Transactions")
        tabs.add("Budgets")
        tabs.add("Forecast")
        tabs.add("Dashboard")
        tabs.add("Categories")

        transactions_tab = tabs.tab("Transactions")
        transactions_tab.grid_rowconfigure(0, weight=1)
        transactions_tab.grid_columnconfigure(0, weight=1)

        budgets_tab = tabs.tab("Budgets")
        budgets_tab.grid_rowconfigure(0, weight=1)
        budgets_tab.grid_columnconfigure(0, weight=1)

        forecast_tab = tabs.tab("Forecast")
        forecast_tab.grid_rowconfigure(0, weight=1)
        forecast_tab.grid_columnconfigure(0, weight=1)

        dashboard_tab = tabs.tab("Dashboard")
        dashboard_tab.grid_rowconfigure(0, weight=1)
        dashboard_tab.grid_columnconfigure(0, weight=1)

        categories_tab = tabs.tab("Categories")
        categories_tab.grid_rowconfigure(0, weight=1)
        categories_tab.grid_columnconfigure(0, weight=1)

        dashboard_view = DashboardView(
            dashboard_tab,
            transaction_service=transaction_service,
            report_service=report_service,
            profile_name=profile.name,
        )
        dashboard_view.grid(row=0, column=0, sticky="nsew")
        self._dashboard_view = dashboard_view

        forecast_view = ForecastView(
            forecast_tab,
            forecast_service=forecast_service,
        )
        forecast_view.grid(row=0, column=0, sticky="nsew")

        budget_view = BudgetView(
            budgets_tab,
            budget_service=budget_service,
            category_service=category_service,
            transaction_service=transaction_service,
            on_changed=forecast_view.refresh,
        )
        budget_view.grid(row=0, column=0, sticky="nsew")

        def _on_transactions_changed() -> None:
            dashboard_view.refresh_charts()
            budget_view.refresh_all()
            forecast_view.refresh()

        tx_view = TransactionView(
            transactions_tab,
            transaction_service=transaction_service,
            category_service=category_service,
            export_service=export_service,
            budget_service=budget_service,
            alert_service=alert_service,
            profile_name=profile.name,
            on_changed=_on_transactions_changed,
        )
        tx_view.grid(row=0, column=0, sticky="nsew")

        def _on_categories_changed() -> None:
            tx_view.refresh_all()
            budget_view.refresh_all()
            forecast_view.refresh()
            dashboard_view.refresh_charts()

        category_view = CategoryView(
            categories_tab,
            category_service=category_service,
            on_changed=_on_categories_changed,
        )
        category_view.grid(row=0, column=0, sticky="nsew")

        def _handle_seed_demo_data() -> None:
            seed_demo_transactions(
                transaction_service=transaction_service,
                category_service=category_service,
                months=6,
            )
            tx_view.refresh_all()
            budget_view.refresh_all()
            forecast_view.refresh()
            dashboard_view.refresh_charts()

        ctk.CTkButton(
            header,
            text="Seed Demo Data",
            width=130,
            fg_color="#27ae60",
            hover_color="#1e8449",
            command=_handle_seed_demo_data,
        ).grid(row=0, column=1, padx=6, pady=12)

        theme_menu = ctk.CTkOptionMenu(
            header,
            values=["system", "light", "dark"],
            width=110,
            command=self._handle_theme_change,
        )
        theme_menu.set(profile.theme)
        theme_menu.grid(row=0, column=2, padx=6, pady=12)

        ctk.CTkButton(
            header,
            text="Switch Profile",
            width=130,
            command=self._handle_switch_profile,
        ).grid(row=0, column=3, padx=(6, 16), pady=12)

        self._active_frame = shell

    def _handle_theme_change(self, new_theme: str) -> None:
        updated = self._profile_service.update_theme(new_theme)
        ctk.set_appearance_mode(updated.theme)
        if self._dashboard_view is not None:
            self._dashboard_view.refresh_charts()

    def _handle_switch_profile(self) -> None:
        self._profile_service.logout()
        self.show_profile_view()

    def run(self) -> None:
        self.mainloop()
