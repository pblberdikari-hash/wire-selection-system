import serial

# Configure the serial port
# Replace 'COMx' with the actual COM port connected to your device (e.g., 'COM3')
# Ensure the baudrate matches the setting of your connected device
ser = serial.Serial('COM9', baudrate=115200, timeout=1) 

try:
    while True:
        # Read a line from the serial port.
        # .readline() waits until a newline character ('\n') is received or timeout occurs.
        # The data is received as bytes, so decode it to a string.
        data = ser.readline().decode('utf-8').strip() 
        data_ = data.split(" ")
        A1 = data_[1]
        A2 = data_[2]
        A5 = data_[3]
        A6 = data_[4]
        if data:
            print(f"1A: {A1}, 2A: {A2}, 5A: {A5}, 6A: {A6} ")

except KeyboardInterrupt:
    print("Serial reading stopped by user.")
finally:
    # Close the serial port when finished
    ser.close()
    print("Serial port closed.")