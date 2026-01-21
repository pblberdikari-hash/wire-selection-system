# core/models.py
from django.db import models

class LogProses(models.Model):
    # Django akan membuat kolom 'id' secara otomatis, tapi kita definisikan agar jelas
    id = models.AutoField(primary_key=True)
    user = models.CharField(max_length=255, blank=True, null=True)
    id_barcode = models.CharField(max_length=255, blank=True, null=True)
    data_current = models.CharField(max_length=10, blank=True, null=True)
    total_work_order = models.CharField(max_length=10, blank=True, null=True)
    remaining = models.IntegerField(blank=True, null=True)
    counter = models.IntegerField(blank=True, null=True)
    work_order = models.IntegerField(blank=True, null=True)
    waktu_mulai = models.DateTimeField(blank=True, null=True)
    waktu_selesai = models.DateTimeField(blank=True, null=True)
    timer = models.CharField(max_length=20, blank=True, null=True)
    durasi_detik = models.IntegerField(blank=True, null=True)

    class Meta:
        managed = False  # Penting: Django tidak akan mengelola tabel ini
        db_table = 'logproses' # Sesuaikan dengan nama tabel baru Anda
        ordering = ['-waktu_mulai'] # Data terbaru akan muncul di atas
# --- TAMBAHKAN MODEL BARU DI SINI ---
class LogDeteksi(models.Model):
    id = models.AutoField(primary_key=True)
    id_proses = models.ForeignKey(LogProses, on_delete=models.CASCADE, db_column='id_proses')
    username = models.CharField(max_length=255, blank=True, null=True)
    id_barcode = models.CharField(max_length=255, blank=True, null=True)
    data_current = models.CharField(max_length=20, blank=True, null=True)
    posisi_terdeteksi = models.CharField(max_length=10, blank=True, null=True)
    kondisi = models.CharField(max_length=10, blank=True, null=True)
    time_actual = models.DateTimeField(blank=True, null=True)
    timer = models.CharField(max_length=20, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'logdeteksi'
        ordering = ['time_actual']