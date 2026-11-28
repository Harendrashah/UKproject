from django.urls import path
from . import views

urlpatterns = [
    path("taxpayers", views.taxpayers),
    path("taxpayers/<int:taxpayer_id>/tax-years", views.tax_years),
    path("tax-years/<int:tax_year_id>", views.tax_year_detail),
    path("tax-years/<int:tax_year_id>/data", views.save_data),
    path("tax-years/<int:tax_year_id>/calculate", views.calculate),
]
