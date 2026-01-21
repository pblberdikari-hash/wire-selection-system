# list_kamera.py
import cv2

index = 0
arr = []
print("Mencari semua kamera yang tersedia...")
while True:
    # Kita gunakan CAP_DSHOW karena ini backend untuk Windows
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.read()[0]:
        break
    else:
        print(f"Kamera ditemukan di indeks: {index}")
        arr.append(index)
    cap.release()
    index += 1

print("\n---------------------------------")
print("Indeks kamera yang tersedia:", arr)
print("Gunakan salah satu indeks ini di kode Anda.")
print("Biasanya, indeks 0 adalah webcam fisik, dan indeks berikutnya (1 atau 2) adalah OBS Virtual Camera.")
print("---------------------------------")