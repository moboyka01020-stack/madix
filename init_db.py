# الكود الكامل والنهائي لملف init_db.py (مع إزالة التشفير)
import sqlite3
from werkzeug.security import generate_password_hash # لم تعد تستخدم هنا

connection = sqlite3.connect('dentrix.db')
cursor = connection.cursor()

# --- (الجداول السابقة) ---
sql_users = """CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('doctor', 'patient')));"""
cursor.execute(sql_users); print("جدول 'users' جاهز.")

sql_patients = """CREATE TABLE IF NOT EXISTS patients (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER UNIQUE, full_name TEXT NOT NULL, phone TEXT, address TEXT, age INTEGER, occupation TEXT, marital_status TEXT, chief_complaint TEXT, medical_history TEXT, surgical_history TEXT, FOREIGN KEY (user_id) REFERENCES users (id));"""
cursor.execute(sql_patients); print("جدول 'patients' جاهز.")

sql_clinical_notes = """CREATE TABLE IF NOT EXISTS clinical_notes (id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id INTEGER NOT NULL, doctor_id INTEGER NOT NULL, record_date DATE DEFAULT (datetime('now','localtime')), department TEXT, diagnosis TEXT, prognosis TEXT, treatment_plan TEXT, instructions TEXT, FOREIGN KEY (patient_id) REFERENCES patients (id), FOREIGN KEY (doctor_id) REFERENCES users (id));"""
cursor.execute(sql_clinical_notes); print("جدول 'clinical_notes' جاهز.")

sql_appointments = """CREATE TABLE IF NOT EXISTS appointments (id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id INTEGER NOT NULL, doctor_id INTEGER NOT NULL, appointment_datetime DATETIME NOT NULL, reason TEXT, status TEXT DEFAULT 'Scheduled', FOREIGN KEY (patient_id) REFERENCES patients (id), FOREIGN KEY (doctor_id) REFERENCES users (id));"""
cursor.execute(sql_appointments); print("جدول 'appointments' جاهز.")

sql_prescriptions = """CREATE TABLE IF NOT EXISTS prescriptions (id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id INTEGER NOT NULL, doctor_id INTEGER NOT NULL, medication_name TEXT NOT NULL, dosage TEXT, frequency TEXT, duration TEXT, prescription_date DATE DEFAULT (datetime('now','localtime')), FOREIGN KEY (patient_id) REFERENCES patients (id), FOREIGN KEY (doctor_id) REFERENCES users (id));"""
cursor.execute(sql_prescriptions); print("جدول 'prescriptions' جاهز.")

sql_radiology = """CREATE TABLE IF NOT EXISTS radiology_uploads (id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id INTEGER NOT NULL, doctor_id INTEGER NOT NULL, notes TEXT, filename TEXT NOT NULL, upload_date DATE DEFAULT (datetime('now','localtime')), FOREIGN KEY (patient_id) REFERENCES patients (id), FOREIGN KEY (doctor_id) REFERENCES users (id));"""
cursor.execute(sql_radiology); print("جدول 'radiology_uploads' جاهز.")

# --- (الجدول الجديد: Cariogram/Risk Assessment) ---
sql_risk_assessment = """
CREATE TABLE IF NOT EXISTS risk_assessment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER UNIQUE NOT NULL,
    score_date DATE DEFAULT (datetime('now','localtime')),
    caries_history INTEGER NOT NULL, 
    diet_frequency INTEGER NOT NULL, 
    fluoride_use INTEGER NOT NULL,    
    parental_compliance INTEGER NOT NULL, 
    caries_risk_level TEXT NOT NULL, 
    risk_percentage INTEGER,          
    FOREIGN KEY (patient_id) REFERENCES patients (id)
);
"""
cursor.execute(sql_risk_assessment)
print("جدول 'risk_assessment' (تقييم المخاطر) جاهز.")


# --- 8. إضافة طبيب افتراضي (كلمة مرور نصية عادية) ---
try:
    default_password = 'doctor123'
    # يتم إدخال كلمة المرور كنص عادي لتجنب مشكلة التشفير المؤقتة
    cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", 
                   ('doctor', default_password, 'doctor'))
    print("تم إضافة طبيب افتراضي 'doctor' بكلمة مرور 'doctor123' (نص عادي).")
except sqlite3.IntegrityError:
    print("الطبيب الافتراضي 'doctor' موجود بالفعل.")

# --- 9. حفظ وإغلاق ---
connection.commit()
connection.close()

print("\n--- تم تحديث قاعدة البيانات 'dentrix.db' بنجاح! ---")