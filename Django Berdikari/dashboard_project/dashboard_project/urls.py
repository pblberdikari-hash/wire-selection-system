# dashboard_project/urls.py
from django.contrib import admin
from django.urls import path, include # Tambahkan include

urlpatterns = [
    path('admin/', admin.site.urls),
    # Arahkan semua request ke root ('') ke file URL aplikasi 'core'
    path('', include('core.urls')), 
]