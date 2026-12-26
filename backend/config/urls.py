from django.urls import path

from sentinel import api

urlpatterns = [
    path("api/dashboard/<str:kpi>", api.dashboard),
    path("api/explain/<str:kpi>/<str:day>", api.explain),
    path("api/review", api.review),
]
