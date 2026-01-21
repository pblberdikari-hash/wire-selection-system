import pandas as pd

# Load Excel file
df = pd.read_excel(r'Database\barcode_data.xlsx', sheet_name='From 2026-06-16 to 2026-06-19')

# Filter rows where Age > 30
#print(df.columns.tolist())
data_barcod = '86C06012'#86C02973 #86C02974 #86C02975 #86C03009 #86C02974
barcod_fd = df[df['efu_ser_no'] == data_barcod] # filter barcode
posisi = df[df['efu_ser_no'] == data_barcod].index[0]
#________Ambil data hasil scan barcode awal______________
prod_no_fd = barcod_fd['prod_no'] #Nilai prod_no
group_no = barcod_fd['ckt_grp_no'] #Nilai prod_no
plan_iss_date = barcod_fd['plan_iss_date'] #plan_iss_date
lot_no = barcod_fd['lot_no'] #lot_no
wire_bndle_qty = barcod_fd['wire_bndle_qty'] #jumlah bndle wire
#________________________________________________________

#Filter ke excel dengan acuan data scan awal
prod_v = df[df['prod_no'] == prod_no_fd[posisi]]
group_v = prod_v[prod_v['ckt_grp_no'] == group_no[posisi]]
issu_date_v = group_v[group_v['plan_iss_date'] == plan_iss_date[posisi]]
lot_no_v = issu_date_v[issu_date_v['lot_no'] == lot_no[posisi]]
wire_t = len(lot_no_v)
#_________________________________________________________

print("ID Barcode     :", data_barcod)
print("Data prod_no   :", prod_no_fd[posisi])
print("Data group_no  :", group_no[posisi])
print("Data iss_date  :", plan_iss_date[posisi])
print("Total wire     :", wire_t )
print("wire_bndle_qty :", wire_bndle_qty[posisi])
