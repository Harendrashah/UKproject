from django.urls import path
from . import views, clients, accountants

urlpatterns = [
    path("companies", views.create_company),
    path("companies/<int:company_id>", clients.company_detail),
    path("clients", clients.clients),
    path("home", clients.home),
    path("companies/<int:company_id>/periods", views.create_period),
    path("accounts", views.accounts),
    path("periods/<int:period_id>", views.period_detail),
    path("periods/<int:period_id>/trial-balance", views.save_trial_balance),
    path("periods/<int:period_id>/trial-balance/upload", views.upload_trial_balance),
    path("periods/<int:period_id>/proceed", views.proceed),
    path("tax/charge", views.tax_charge),
    path("periods/<int:period_id>/tax-computation", views.tax_computation),
    path("periods/<int:period_id>/opening-values", views.opening_values),
    path("periods/<int:period_id>/accounts", views.accounts_production),
    path("periods/<int:period_id>/accounts-notes", views.accounts_notes),
    path("periods/<int:period_id>/review", views.review),
    path("periods/<int:period_id>/ixbrl", views.period_ixbrl),
    path("accountants", accountants.accountants),
    path("accountants/<int:accountant_id>", accountants.accountant_detail),
    path("periods/<int:period_id>/details", views.period_details),
    path("periods/<int:period_id>/delete", views.delete_period),
]