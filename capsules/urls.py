from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.HealthView.as_view()),
    path("cron/notifications/", views.CronView.as_view()),
    path("capsules/", views.CapsuleCreateView.as_view(), name="capsule-create"),
    path("capsules/<str:token>/", views.CapsuleStatusView.as_view(), name="capsule-status"),
    path("capsules/<str:token>/contributions/", views.ContributionCreateView.as_view(),
         name="contribution-create"),
    path("capsules/<str:token>/reveal/", views.RevealView.as_view(), name="capsule-reveal"),
    path("capsules/<str:token>/media/<uuid:media_id>/", views.MediaView.as_view(),
         name="capsule-media"),
]
