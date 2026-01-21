# core/urls.py
from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    # URL untuk dashboard utama
    path('', views.dashboard_view, name='dashboard'),

    # URL BARU untuk download Excel
    path('download-excel/', views.download_excel_view, name='download_excel'),

     # --- URL BARU ---
    path('livecam/', views.livecam_view, name='livecam'),
    path('video_feed/', views.video_feed_view, name='video_feed'),
    path('api/get_active_process/', views.api_get_active_process, name='api_get_active_process'),
    path('proses/delete/<int:pk>/', views.delete_proses_view, name='delete_proses'),
    path('proses/<int:proses_id>/', views.proses_detail_view, name='proses_detail'),
    path('log-kesalahan/', views.log_kesalahan_view, name='log_kesalahan'),
    path('log-kesalahan/download/', views.download_log_deteksi_excel, name='download_log_deteksi_excel'),
    path('log-deteksi/delete/<int:pk>/', views.delete_log_deteksi_view, name='delete_log_deteksi'),
    path('login/', auth_views.LoginView.as_view(template_name='core/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
]

