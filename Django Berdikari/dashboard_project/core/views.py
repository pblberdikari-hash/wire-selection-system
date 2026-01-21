# core/views.py

# --- IMPORT DASAR & UNTUK DASBOR ---
from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator
from .models import LogProses # Menggunakan model baru
from django.db.models import Count, Sum
from django.db.models.functions import TruncDay
import json
from datetime import datetime, timedelta
import numpy as np
# --- IMPORT UNTUK FITUR LAINNYA ---
import pandas as pd
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
import cv2
from ultralytics import YOLO
from .models import LogProses, LogDeteksi
from django.utils import timezone
import threading
import time
from django.contrib.auth.decorators import login_required
# ===================================================================
# ===== BAGIAN 1: VIEWS UNTUK DASBOR UTAMA & FITUR TERKAIT
# ===================================================================
# GANTI seluruh fungsi dashboard_view Anda dengan versi ini

@login_required
def dashboard_view(request):
    end_date = datetime.now().strftime('%Y-%m-%d')
    start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

    if request.GET.get('start_date') and request.GET.get('start_date') != '':
        start_date = request.GET.get('start_date')
    if request.GET.get('end_date') and request.GET.get('end_date') != '':
        end_date = request.GET.get('end_date')

    # --- PERBAIKAN LOGIKA TANGGAL ---
    # Konversi KEDUA string tanggal menjadi objek datetime yang "aware"
    start_date_dt = datetime.strptime(start_date, '%Y-%m-%d')
    start_date_query = timezone.make_aware(start_date_dt)

    end_date_dt = datetime.strptime(end_date, '%Y-%m-%d')
    end_date_query = timezone.make_aware(end_date_dt + timedelta(days=1))
    # --------------------------------

    history_data = LogProses.objects.filter(
        waktu_mulai__range=[start_date_query, end_date_query] # <-- Menggunakan variabel yang sudah benar
    ).order_by('waktu_mulai') # Diubah agar data terbaru di atas
    
    total_errors_count = LogDeteksi.objects.filter(
        kondisi='salah', 
        time_actual__range=[start_date_query, end_date_query] # <-- Juga diperbaiki di sini
    ).count()
    
    # ... Sisa kode Anda untuk paginasi dan grafik tidak perlu diubah ...
    paginator = Paginator(history_data, 10)
    page_number = request.GET.get('page')
    if not page_number:
        page_number = paginator.num_pages
    history_page_obj = paginator.get_page(page_number)
    
    proses_per_hari = history_data.annotate(hari=TruncDay('waktu_mulai')).values('hari').annotate(jumlah=Count('id')).order_by('hari')
    durasi_per_hari = history_data.annotate(hari=TruncDay('waktu_mulai')).values('hari').annotate(total_durasi=Sum('durasi_detik')).order_by('hari')

    chart_labels = json.dumps([d['hari'].strftime('%d %b') for d in proses_per_hari])
    chart_data_proses = json.dumps([d['jumlah'] for d in proses_per_hari])
    chart_data_durasi = json.dumps([(d['total_durasi'] / 60) if d['total_durasi'] else 0 for d in durasi_per_hari])

    context = {
        'history_page_obj': history_page_obj,
        'total_proses': paginator.count,
        'total_errors': total_errors_count,
        'start_date_form': start_date, 
        'end_date_form': end_date,
        'chart_labels': chart_labels, 
        'chart_data_proses': chart_data_proses,
        'chart_data_durasi': chart_data_durasi,
    }
    return render(request, 'core/dashboard.html', context)

def download_excel_view(request):
    end_date = datetime.now().strftime('%Y-%m-%d')
    start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
    if request.GET.get('start_date') and request.GET.get('start_date') != '':
        start_date = request.GET.get('start_date')
    if request.GET.get('end_date') and request.GET.get('end_date') != '':
        end_date = request.GET.get('end_date')
    end_date_dt = datetime.strptime(end_date, '%Y-%m-%d')
    end_date_query = timezone.make_aware(end_date_dt + timedelta(days=1))
    queryset = LogProses.objects.filter(waktu_mulai__range=[start_date, end_date_query]).order_by('waktu_mulai')
    data_for_excel = list(queryset.values('user','id_barcode', 'total_work_order', 'data_current', 'remaining', 'counter', 'waktu_mulai', 'waktu_selesai', 'timer', 'durasi_detik', 'work_order'))
    df = pd.DataFrame(data_for_excel)
    df.rename(columns={'user': 'User','id_barcode': 'ID Barcode', 'total_work_order': 'Total Work Order', 'data_current': 'Data Current', 'remaining': 'Jml Siklus (Awal)', 'counter': 'Jml Selesai', 'waktu_mulai': 'Waktu Mulai', 'waktu_selesai': 'Waktu Selesai', 'timer': 'Timer', 'durasi_detik': 'Durasi (Detik)', 'work_order': 'Work Order'}, inplace=True)
    if not df.empty:
        df['Waktu Mulai'] = pd.to_datetime(df['Waktu Mulai']).dt.tz_localize(None)
        df['Waktu Selesai'] = pd.to_datetime(df['Waktu Selesai']).dt.tz_localize(None)
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    nama_file = f"laporan_proses_kerja_{datetime.now().strftime('%Y-%m-%d')}.xlsx"
    response['Content-Disposition'] = f'attachment; filename="{nama_file}"'
    df.to_excel(response, index=False)
    return response

def delete_proses_view(request, pk):
    proses_to_delete = get_object_or_404(LogProses, pk=pk)
    if request.method == 'POST':
        proses_to_delete.delete()
    return redirect('dashboard')

def api_get_active_process(request):
    try:
        latest_active_process = LogProses.objects.filter(waktu_selesai__isnull=True).latest('waktu_mulai')
        data = {'data_current': latest_active_process.data_current}
    except LogProses.DoesNotExist:
        data = {'data_current': None}
    return JsonResponse(data)

# --- FUNGSI BARU YANG HILANG ---
def proses_detail_view(request, proses_id):
    proses = get_object_or_404(LogProses, pk=proses_id)
    detections = LogDeteksi.objects.filter(id_proses=proses_id)
    total_benar = detections.filter(kondisi='benar').count()
    total_salah = detections.filter(kondisi='salah').count()
    pie_chart_labels = json.dumps(['Benar', 'Salah'])
    pie_chart_data = json.dumps([total_benar, total_salah])
    context = {
        'proses': proses,
        'detections': detections,
        'total_benar': total_benar,
        'total_salah': total_salah,
        'pie_chart_labels': pie_chart_labels,
        'pie_chart_data': pie_chart_data
    }
    return render(request, 'core/proses_detail.html', context)
@login_required
def log_kesalahan_view(request):
    """
    Menampilkan log deteksi SALAH, dengan grafik kesalahan per hari dan per slot.
    """
    start_date = request.GET.get('start_date', (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
    end_date = request.GET.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    
    try:
        end_date_dt = datetime.strptime(end_date, '%Y-%m-%d')
        end_date_query = timezone.make_aware(end_date_dt + timedelta(days=1))
        start_date_dt = datetime.strptime(start_date, '%Y-%m-%d')
        start_date_query = timezone.make_aware(start_date_dt)
    except ValueError:
        end_date = datetime.now().strftime('%Y-%m-%d')
        start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        end_date_dt = datetime.strptime(end_date, '%Y-%m-%d')
        end_date_query = timezone.make_aware(end_date_dt + timedelta(days=1))
        start_date_dt = datetime.strptime(start_date, '%Y-%m-%d')
        start_date_query = timezone.make_aware(start_date_dt)

    # Query utama HANYA untuk deteksi 'salah'
    error_logs = LogDeteksi.objects.filter(
        kondisi='salah',
        time_actual__range=[start_date_query, end_date_query]
    ).select_related('id_proses').order_by('time_actual')

    # --- DATA UNTUK GRAFIK BARU ---
    # 1. Grafik Kesalahan per Hari
    errors_per_day = error_logs.values('time_actual__date').annotate(count=Count('id')).order_by('time_actual__date')

    # 2. Grafik Slot Paling Sering Salah
    error_by_slot = error_logs.values('posisi_terdeteksi').annotate(count=Count('id')).order_by('-count')
    
    # Menyiapkan data untuk dikirim ke template
    context = {
        'chart_labels_harian': json.dumps([d['time_actual__date'].strftime('%d %b') for d in errors_per_day]),
        'chart_data_harian': json.dumps([d['count'] for d in errors_per_day]),
        'chart_labels_slot': json.dumps([d['posisi_terdeteksi'] for d in error_by_slot]),
        'chart_data_slot': json.dumps([d['count'] for d in error_by_slot]),
        'start_date_form': start_date,
        'end_date_form': end_date,
    }
    
    # --- Paginasi ---
    paginator = Paginator(error_logs, 10)
    page_number = request.GET.get('page')
    if not page_number:
        page_number = paginator.num_pages
    context['page_obj'] = paginator.get_page(page_number)
    
    return render(request, 'core/log_deteksi.html', context)


def delete_log_deteksi_view(request, pk):
    """Menangani penghapusan satu baris log deteksi."""
    log_to_delete = get_object_or_404(LogDeteksi, pk=pk)
    if request.method == 'POST':
        log_to_delete.delete()
    # Kembali ke halaman log deteksi setelah menghapus
    return redirect('log_kesalahan')


def download_log_deteksi_excel(request):
    """Menangani download data log deteksi ke Excel."""
    start_date = request.GET.get('start_date', (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
    end_date = request.GET.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    end_date_dt = datetime.strptime(end_date, '%Y-%m-%d')
    end_date_query = timezone.make_aware(end_date_dt + timedelta(days=1))
    start_date_query = datetime.strptime(start_date, '%Y-%m-%d')

    queryset = LogDeteksi.objects.filter(
        time_actual__range=[start_date_query, end_date_query]
    ).order_by('time_actual')
    
    data_for_excel = list(queryset.values(
        'id_proses_id', 'username','id_barcode', 'data_current', 'posisi_terdeteksi', 
        'kondisi', 'time_actual', 'timer'
    ))
    df = pd.DataFrame(data_for_excel)
    df.rename(columns={'id_proses_id': 'ID Proses Induk', 'username': 'User','id_barcode': 'ID Barcode'}, inplace=True)

    if not df.empty:
        df['time_actual'] = pd.to_datetime(df['time_actual']).dt.tz_localize(None)

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    nama_file = f"laporan_deteksi_{datetime.now().strftime('%Y-%m-%d')}.xlsx"
    response['Content-Disposition'] = f'attachment; filename="{nama_file}"'
    df.to_excel(response, index=False)
    return response

# ===================================================================
# ===== BAGIAN 2: VIEWS UNTUK LIVE CAMERA (VERSI FINAL DENGAN ARUCO)
# ===================================================================

camera_lock = threading.Lock()
current_frame = None
running = True

def camera_capture():
    global current_frame, running
    # Ganti index sesuai device-mu, misal 0 untuk webcam atau 1 untuk OBS
    cap = cv2.VideoCapture(1, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    cap.set(cv2.CAP_PROP_FPS, 30)

    if not cap.isOpened():
        print("❌ Kamera tidak bisa dibuka, cek device index atau OBS Virtual Camera.")
        return

    print("✅ Kamera berhasil dibuka, streaming berjalan...")
    while running:
        ret, frame = cap.read()
        if not ret:
            # kalau gagal baca frame, tunggu sebentar
            time.sleep(0.05)
            continue
        with camera_lock:
            current_frame = frame
        # Biar CPU ga 100% terus
        time.sleep(0.01)

    cap.release()
    print("🔒 Kamera ditutup.")

# Jalankan thread kamera saat server start
t = threading.Thread(target=camera_capture, daemon=True)
t.start()

# ====== STREAMING FRAME ======
def generate_frames():
    while True:
        frame_copy = None
        with camera_lock:
            if current_frame is not None:
                frame_copy = current_frame.copy()

        if frame_copy is not None:
            ret, buffer = cv2.imencode('.jpg', frame_copy, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if ret:
                frame_bytes = buffer.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        else:
            # placeholder kalau belum ada frame
            placeholder = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(placeholder, 'Waiting for Camera...', (50, 240),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            ret, buffer = cv2.imencode('.jpg', placeholder)
            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

        # turunkan CPU usage
        time.sleep(0.03)

# ====== DJANGO VIEWS ======
def livecam_view(request):
    return render(request, 'core/livecam.html')

def video_feed_view(request):
    return StreamingHttpResponse(
        generate_frames(),
        content_type='multipart/x-mixed-replace; boundary=frame'
    )
