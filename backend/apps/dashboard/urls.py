from django.urls import path
from .views import DashboardOverviewView, SintesePortalView

urlpatterns = [
    path('sintese', SintesePortalView.as_view(), name='dashboard_sintese_no_slash'),
    path('sintese/', SintesePortalView.as_view(), name='dashboard_sintese'),
    path('overview', DashboardOverviewView.as_view(), name='dashboard_overview_no_slash'),
    path('overview/', DashboardOverviewView.as_view(), name='dashboard_overview'),
]
