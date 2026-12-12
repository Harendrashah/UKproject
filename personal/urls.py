from django.urls import path
from . import rules_api, views

urlpatterns = [
    path("taxpayers", views.taxpayers),
    path("taxpayers/<int:taxpayer_id>/tax-years", views.tax_years),
    path("tax-years/<int:tax_year_id>", views.tax_year_detail),
    path("tax-years/<int:tax_year_id>/data", views.save_data),
    path("tax-years/<int:tax_year_id>/calculate", views.calculate),
    path("tax-years/<int:tax_year_id>/payments", views.payments_list),
    path("tax-years/<int:tax_year_id>/payments/<int:payment_id>", views.payment_delete),
    path("rules", rules_api.rules_index),
    path("rules/<str:kind>/<int:year>", rules_api.rule_detail),
]
