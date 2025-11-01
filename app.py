# --- 1. استيراد الأدوات ---
import sqlite3
import os
from werkzeug.utils import secure_filename 
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask import send_from_directory 
from flask_session import Session 
from werkzeug.security import check_password_hash, generate_password_hash 

# --- 2. إعدادات رفع الملفات ---
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

# --- 3. تهيئة التطبيق ---
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# --- 4. إعدادات الجلسة (Session) ---
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_TYPE'] = 'filesystem'
Session(app)

# --- 5. مفتاح سري (SECRET_KEY) ---
app.config['SECRET_KEY'] = 'my_secret_key_12345'

# --- دالة اتصال مخصصة لتفعيل المفاتيح الأجنبية ---
def get_db_connection():
    """
    Creates a database connection, sets row_factory, and importantly,
    enables foreign key constraints (PRAGMA foreign_keys = ON;)
    to allow cascading deletes.
    """
    conn = sqlite3.connect('dentrix.db')
    conn.row_factory = sqlite3.Row
    # *** الخطوة الحاسمة: تفعيل المفاتيح الأجنبية لتمكين الحذف المتسلسل ***
    conn.execute('PRAGMA foreign_keys = ON;')
    return conn
# ----------------------------------------------------------------------


# (وظيفة مساعدة للتحقق من امتداد الملف)
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- 6. المسار (الصفحة) الرئيسية (عرض صفحة تسجيل الدخول) ---
@app.route('/')
def show_login_page():
    if 'user_id' in session:
        if session['role'] == 'doctor':
            return redirect(url_for('dashboard'))
        elif session['role'] == 'patient':
            return redirect(url_for('my_portal'))
    return render_template('login.html')

# --- 7. مسار استقبال بيانات تسجيل الدخول ---
@app.route('/login', methods=['POST'])
def handle_login():
    username = request.form.get('username')
    password = request.form.get('password')
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cursor.fetchone() 
    conn.close()
    
    # تجاوز فحص التشفير للحل المؤقت
    if user:
        if user['password'] == password: 
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash(f'Welcome, {session["username"]}!', 'success')
            if user['role'] == 'doctor':
                return redirect(url_for('dashboard'))
            elif user['role'] == 'patient':
                return redirect(url_for('my_portal'))
        else:
            flash('Invalid username or password!', 'danger')
            return redirect(url_for('show_login_page'))
    else:
        flash('Invalid username or password!', 'danger')
        return redirect(url_for('show_login_page'))

# --- 8. مسار عرض صفحة "تسجيل مريض" ---
@app.route('/register_patient')
def show_register_page():
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized to access this page', 'danger')
        return redirect(url_for('show_login_page'))
    return render_template('register_patient.html')

# --- 9. مسار استقبال بيانات المريض الجديد ---
@app.route('/add_patient', methods=['POST'])
def handle_add_patient():
    if 'user_id' not in session or session['role'] != 'doctor':
        return redirect(url_for('show_login_page'))
    name = request.form.get('full_name')
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO patients (full_name, phone, address, age, occupation, marital_status, 
                            chief_complaint, medical_history, surgical_history)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (name, request.form.get('phone'), request.form.get('address'), request.form.get('age', type=int), 
          request.form.get('occupation'), request.form.get('marital_status'), 
          request.form.get('chief_complaint'), request.form.get('medical_history'), request.form.get('surgical_history')))
    conn.commit() 
    conn.close()
    flash(f"Patient '{name}' has been registered successfully!", 'success')
    return redirect(url_for('dashboard'))

# --- 10. صفحة لوحة التحكم (للطبيب) ---
def get_stats_count():
    """Calculates general statistics for the dashboard."""
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. إجمالي المرضى
    cursor.execute("SELECT COUNT(id) FROM patients")
    total_patients = cursor.fetchone()[0]
    
    # 2. المواعيد القادمة (من الآن فصاعدًا)
    cursor.execute("SELECT COUNT(id) FROM appointments WHERE appointment_datetime >= date('now')")
    upcoming_appointments = cursor.fetchone()[0]

    # 3. المواعيد اليوم
    cursor.execute("SELECT COUNT(id) FROM appointments WHERE strftime('%Y-%m-%d', appointment_datetime) = date('now')")
    today_appointments = cursor.fetchone()[0]

    conn.close()
    return total_patients, upcoming_appointments, today_appointments

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You must be logged in to view this page', 'warning')
        return redirect(url_for('show_login_page'))
    
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, full_name, phone FROM patients ORDER BY id DESC")
    patients_list = cursor.fetchall()
    conn.close()
    
    # جلب الإحصائيات
    total_patients, upcoming_appointments, today_appointments = get_stats_count()
    
    return render_template('dashboard.html', 
                           username=session['username'], 
                           role=session['role'],
                           patients=patients_list, 
                           total_patients=total_patients,
                           upcoming_appointments=upcoming_appointments,
                           today_appointments=today_appointments)

# --- 10.5. البحث ---
@app.route('/search', methods=['GET', 'POST'])
def handle_search():
    if 'user_id' not in session or session['role'] != 'doctor':
        return redirect(url_for('show_login_page'))
        
    search_query = request.form.get('query')
    patients_list = []
    
    if search_query:
        # استخدام الدالة المساعدة
        conn = get_db_connection()
        cursor = conn.cursor()
        search_pattern = '%' + search_query + '%'
        cursor.execute("""
            SELECT id, full_name, phone FROM patients 
            WHERE full_name LIKE ? OR phone LIKE ?
            ORDER BY full_name ASC
        """, (search_pattern, search_pattern))
        patients_list = cursor.fetchall()
        conn.close()
        
    total_patients, upcoming_appointments, today_appointments = get_stats_count()

    return render_template('dashboard.html', 
                           username=session['username'], 
                           role=session['role'],
                           patients=patients_list,
                           search_performed=True,
                           search_query=search_query,
                           total_patients=total_patients,
                           upcoming_appointments=upcoming_appointments,
                           today_appointments=today_appointments)

# --- 11. صفحة عرض ملف المريض (للطبيب) ---
@app.route('/patient/<int:patient_id>')
def view_patient(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized to access this page', 'danger')
        return redirect(url_for('show_login_page'))

    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM patients WHERE id = ?", (patient_id,))
    patient_data = cursor.fetchone() 
    cursor.execute("SELECT * FROM clinical_notes WHERE patient_id = ? ORDER BY record_date DESC", (patient_id,))
    notes_list = cursor.fetchall() 
    cursor.execute("SELECT * FROM appointments WHERE patient_id = ? AND appointment_datetime >= date('now') ORDER BY appointment_datetime ASC LIMIT 1", (patient_id,)) 
    next_appointment = cursor.fetchone() 
    cursor.execute("SELECT * FROM appointments WHERE patient_id = ? ORDER BY appointment_datetime DESC", (patient_id,))
    appointments_list = cursor.fetchall() 
    cursor.execute("SELECT *, strftime('%Y-%m-%d', prescription_date) as prescription_date FROM prescriptions WHERE patient_id = ? ORDER BY prescription_date DESC", (patient_id,))
    prescriptions_list = cursor.fetchall()
    cursor.execute("SELECT *, strftime('%Y-%m-%d', upload_date) as upload_date FROM radiology_uploads WHERE patient_id = ? ORDER BY upload_date DESC", (patient_id,))
    xrays_list = cursor.fetchall()
    
    cursor.execute("SELECT * FROM risk_assessment WHERE patient_id = ? ORDER BY score_date DESC LIMIT 1", (patient_id,))
    risk_score = cursor.fetchone()
    
    conn.close()

    if patient_data is None:
        flash('Patient not found', 'danger')
        return redirect(url_for('dashboard'))

    return render_template('patient_profile.html', 
                           patient=patient_data, 
                           notes=notes_list,
                           appointments=appointments_list, 
                           next_appointment=next_appointment, 
                           prescriptions=prescriptions_list,
                           xrays=xrays_list,
                           risk_score=risk_score) 

# --- 11.5. التعديل ---
@app.route('/patient/<int:patient_id>/edit', methods=['GET', 'POST'])
def edit_patient(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized to access this page', 'danger')
        return redirect(url_for('show_login_page'))

    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patients WHERE id = ?", (patient_id,))
    patient_data = cursor.fetchone()
    conn.close()

    if patient_data is None:
        flash('Patient not found', 'danger')
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        name = request.form.get('full_name')
        phone = request.form.get('phone')
        address = request.form.get('address')
        age = request.form.get('age', type=int) 
        occupation = request.form.get('occupation')
        marital_status = request.form.get('marital_status')
        complaint = request.form.get('chief_complaint')
        med_history = request.form.get('medical_history')
        surg_history = request.form.get('surgical_history')

        # استخدام الدالة المساعدة
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE patients SET 
                full_name = ?, phone = ?, address = ?, age = ?, occupation = ?, 
                marital_status = ?, chief_complaint = ?, medical_history = ?, surgical_history = ?
            WHERE id = ?
        """, (name, phone, address, age, occupation, marital_status, 
              complaint, med_history, surg_history, patient_id))
        conn.commit()
        conn.close()

        flash(f"Patient profile for '{name}' updated successfully!", 'success')
        return redirect(url_for('view_patient', patient_id=patient_id))

    return render_template('edit_patient.html', patient=patient_data)


# --- 11.7. حذف المريض وسجلاته المرتبطة (Cascading Delete) ---
@app.route('/patient/<int:patient_id>/delete', methods=['POST'])
def delete_patient(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized to perform this action!', 'danger')
        return redirect(url_for('show_login_page'))

    # استخدام الدالة المساعدة لفتح الاتصال وتفعيل Foreign Keys
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # 1. حذف جميع السجلات المرتبطة (الآن نعتمد على Foreign Key CASCADE لكن نترك الحذف الصريح للتأكد)
        cursor.execute("DELETE FROM clinical_notes WHERE patient_id = ?", (patient_id,))
        cursor.execute("DELETE FROM appointments WHERE patient_id = ?", (patient_id,))
        cursor.execute("DELETE FROM prescriptions WHERE patient_id = ?", (patient_id,))
        cursor.execute("DELETE FROM radiology_uploads WHERE patient_id = ?", (patient_id,))
        cursor.execute("DELETE FROM risk_assessment WHERE patient_id = ?", (patient_id,))
        cursor.execute("DELETE FROM service_reviews WHERE patient_id = ?", (patient_id,)) # حذف سجلات التقييم
        
        # 2. حذف حساب المستخدم المرتبط (إذا كان موجوداً)
        cursor.execute("SELECT user_id FROM patients WHERE id = ?", (patient_id,))
        user_row = cursor.fetchone()
        
        # التحقق مما إذا كان هناك user_id قبل محاولة حذفه
        if user_row and user_row[0]: 
            user_id = user_row[0]
            cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
        
        # 3. حذف سجل المريض نفسه
        cursor.execute("DELETE FROM patients WHERE id = ?", (patient_id,))

        conn.commit()
        flash(f'✅ Patient (ID: {patient_id}) and all associated records have been successfully deleted.', 'success')
        return redirect(url_for('dashboard'))

    except Exception as e:
        conn.rollback()
        flash(f'❌ Error during deletion: {e}', 'danger')
        return redirect(url_for('view_patient', patient_id=patient_id))

    finally:
        conn.close()


# --- 12. مسار حفظ السجل السريري الجديد (للطبيب) ---
@app.route('/patient/<int:patient_id>/add_note', methods=['POST'])
def handle_add_note(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized', 'danger'); return redirect(url_for('show_login_page'))
    department = request.form.get('department'); diagnosis = request.form.get('diagnosis'); prognosis = request.form.get('prognosis'); treatment_plan = request.form.get('treatment_plan'); instructions = request.form.get('instructions'); doctor_id = session['user_id']
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO clinical_notes (patient_id, doctor_id, department, diagnosis, prognosis, treatment_plan, instructions) VALUES (?, ?, ?, ?, ?, ?, ?)", (patient_id, doctor_id, department, diagnosis, prognosis, treatment_plan, instructions))
    conn.commit(); conn.close()
    flash('Clinical Note saved successfully!', 'success')
    return redirect(url_for('view_patient', patient_id=patient_id))

# --- 13. مسار حفظ الموعد الجديد ---
@app.route('/patient/<int:patient_id>/add_appointment', methods=['POST'])
def handle_add_appointment(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized', 'danger'); return redirect(url_for('show_login_page'))
    app_datetime = request.form.get('appointment_datetime'); reason = request.form.get('reason'); doctor_id = session['user_id'] 
    if not app_datetime:
        flash('Appointment date and time are required', 'danger')
        return redirect(url_for('view_patient', patient_id=patient_id))
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO appointments (patient_id, doctor_id, appointment_datetime, reason) VALUES (?, ?, ?, ?)", (patient_id, doctor_id, app_datetime, reason))
    conn.commit(); conn.close()
    flash('Appointment booked successfully!', 'success')
    return redirect(url_for('view_patient', patient_id=patient_id))

# --- 14. مسار حفظ الوصفة الطبية (الأدوية) ---
@app.route('/patient/<int:patient_id>/add_prescription', methods=['POST'])
def handle_add_prescription(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized', 'danger'); return redirect(url_for('show_login_page'))
    med_name = request.form.get('medication_name'); dosage = request.form.get('dosage'); frequency = request.form.get('frequency'); duration = request.form.get('duration'); doctor_id = session['user_id']
    if not med_name:
        flash('Medication name is required', 'danger')
        return redirect(url_for('view_patient', patient_id=patient_id))
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO prescriptions (patient_id, doctor_id, medication_name, dosage, frequency, duration) VALUES (?, ?, ?, ?, ?, ?)", (patient_id, doctor_id, med_name, dosage, frequency, duration))
    conn.commit(); conn.close()
    flash('Prescription added successfully!', 'success')
    return redirect(url_for('view_patient', patient_id=patient_id))

# --- 14.5. مسار حفظ تقييم المخاطر ---
@app.route('/patient/<int:patient_id>/risk_assessment', methods=['POST'])
def handle_risk_assessment(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized', 'danger'); return redirect(url_for('show_login_page'))
    
    # 1. جلب البيانات كأرقام صحيحة
    caries_history_score = request.form.get('caries_history', type=int)
    diet_frequency_score = request.form.get('diet_frequency', type=int)
    fluoride_use_score = request.form.get('fluoride_use', type=int)
    parental_compliance_score = request.form.get('parental_compliance', type=int)

    # 2. حساب المخاطر (Cariogram Logic Simplified)
    MAX_RISK_POINTS = 20
    total_risk_points = (caries_history_score + diet_frequency_score + 
                         fluoride_use_score + parental_compliance_score)
                         
    risk_percentage = round((total_risk_points / MAX_RISK_POINTS) * 100)

    # تحديد مستوى الخطر
    if risk_percentage <= 25:
        risk_level = "LOW"
    elif risk_percentage <= 50:
        risk_level = "MODERATE"
    elif risk_percentage <= 75:
        risk_level = "HIGH"
    else:
        risk_level = "VERY HIGH"


    # 3. حفظ النتيجة
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        REPLACE INTO risk_assessment (patient_id, caries_history, diet_frequency, fluoride_use, parental_compliance, caries_risk_level, risk_percentage)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (patient_id, caries_history_score, diet_frequency_score, fluoride_use_score, parental_compliance_score, risk_level, risk_percentage))
    conn.commit()
    conn.close()

    flash(f'Risk assessment saved! Risk Level: {risk_level} ({risk_percentage}%)', 'success')
    return redirect(url_for('view_patient', patient_id=patient_id))


# --- 14.7. مسار حفظ طلب الاستشارة الأونلاين (للمريض) ---
@app.route('/my_portal/submit_consultation', methods=['POST'])
def handle_online_consultation():
    if 'user_id' not in session or session['role'] != 'patient':
        flash('You must be logged in as a patient to submit a consultation.', 'danger'); 
        return redirect(url_for('show_login_page'))

    patient_data = request.form.get('patient_id')
    subject = request.form.get('subject')
    details = request.form.get('details')
    files = request.files.getlist('photos[]') 

    # 1. تحقق من الملفات وحفظها
    uploaded_filenames = []
    for file in files:
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            safe_filename = f"consult_{patient_data}_{os.urandom(4).hex()}_{filename}" 
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], safe_filename))
            uploaded_filenames.append(safe_filename)
    
    # 2. حفظ الاستشارة كـ (Clinical Note) للطبيب للمراجعة
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    
    full_note = (
        f"Online Consultation Request: {subject}\n"
        f"Details: {details}\n"
        f"Attached Files: {', '.join(uploaded_filenames) if uploaded_filenames else 'None'}"
    )

    cursor.execute("""
        INSERT INTO clinical_notes (patient_id, doctor_id, department, diagnosis, prognosis, treatment_plan, instructions) 
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (patient_data, patient_data, 'Online Consult', subject, 'Pending Review', full_note, 'Patient will be contacted via phone/email.'))

    conn.commit(); conn.close()

    flash('✅ Your consultation request has been submitted successfully! The doctor will review the photos and contact you soon.', 'success')
    return redirect(url_for('my_portal'))

# --- 14.8. مسار حفظ تقييم الخدمة (للمريض) ---
@app.route('/my_portal/submit_review', methods=['POST'])
def handle_submit_review():
    if 'user_id' not in session or session['role'] != 'patient':
        flash('You are not authorized to submit a review.', 'danger')
        return redirect(url_for('show_login_page'))

    patient_id = request.form.get('patient_id')
    rating = request.form.get('rating', type=int)
    service = request.form.get('service_type')
    comments = request.form.get('comments')

    if rating is None or rating < 1 or rating > 5:
        flash('Please provide a rating between 1 and 5.', 'danger')
        return redirect(url_for('my_portal'))
    
    # 1. حفظ التقييم في الجدول الجديد
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO service_reviews (patient_id, rating, service_type, comments)
        VALUES (?, ?, ?, ?)
    """, (patient_id, rating, service, comments))

    conn.commit()
    conn.close()

    flash(f'⭐ Thank you for your feedback! Rating: {rating}/5', 'success')
    return redirect(url_for('my_portal'))


# --- 15. مسار حفظ ملف الأشعة المرفوع ---
@app.route('/patient/<int:patient_id>/add_xray', methods=['POST'])
def handle_add_xray(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized', 'danger'); return redirect(url_for('show_login_page'))
    if 'xray_file' not in request.files:
        flash('No file part found', 'danger'); return redirect(url_for('view_patient', patient_id=patient_id))
    file = request.files['xray_file']; notes = request.form.get('notes'); doctor_id = session['user_id']
    if file.filename == '':
        flash('No selected file', 'danger'); return redirect(url_for('view_patient', patient_id=patient_id))
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        # استخدام الدالة المساعدة
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO radiology_uploads (patient_id, doctor_id, notes, filename) VALUES (?, ?, ?, ?)", (patient_id, doctor_id, notes, filename))
        conn.commit(); conn.close()
        flash('X-Ray uploaded successfully!', 'success')
    else:
        flash('File type not allowed (only png, jpg, jpeg)', 'danger')
    return redirect(url_for('view_patient', patient_id=patient_id))

# --- 16. مسار لعرض الصور المرفوعة ---
@app.route('/uploads/<filename>')
def serve_upload(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# --- 17. مسار إنشاء حساب مستخدم للمريض (للطبيب) ---
@app.route('/patient/<int:patient_id>/create_user')
def create_patient_user(patient_id):
    if 'user_id' not in session or session['role'] != 'doctor':
        flash('You are not authorized', 'danger'); return redirect(url_for('show_login_page'))
    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patients WHERE id = ?", (patient_id,))
    patient = cursor.fetchone()
    if patient is None:
        flash('Patient already has an account or does not exist', 'warning'); return redirect(url_for('view_patient', patient_id=patient_id))
    
    # التحقق من عدم وجود حساب مسبق
    if patient['user_id'] is not None:
         flash('This patient already has a user account linked.', 'warning'); return redirect(url_for('view_patient', patient_id=patient_id))

    default_username = f"patient_{patient_id}"; default_password = "dentrix123";
    hashed_password = default_password 
    try:
        cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", (default_username, hashed_password, 'patient'))
        new_user_id = cursor.lastrowid 
        cursor.execute("UPDATE patients SET user_id = ? WHERE id = ?", (new_user_id, patient_id))
        conn.commit()
        flash(f"Account created successfully! Username: {default_username} | Password: {default_password}", 'success')
    except sqlite3.IntegrityError:
        conn.rollback(); flash(f'Error: Username (patient_{patient_id}) already exists.', 'danger')
    finally:
        conn.close()
    return redirect(url_for('view_patient', patient_id=patient_id))

# --- 19. بوابة المريض (تصحيح التكرار وجلب كل البيانات) ---
@app.route('/my_portal')
def my_portal():
    if 'user_id' not in session or session['role'] != 'patient':
        flash('You are not authorized to access this page', 'danger'); return redirect(url_for('show_login_page'))

    # استخدام الدالة المساعدة
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM patients WHERE user_id = ?", (session['user_id'],))
    patient_data = cursor.fetchone()
    
    notes_list = []; all_appointments_list = []; next_appointment = None; prescriptions_list = []; xrays_list = []; risk_score = None; service_reviews = []

    if patient_data:
        patient_real_id = patient_data['id']
        cursor.execute("SELECT * FROM clinical_notes WHERE patient_id = ? ORDER BY record_date DESC", (patient_real_id,))
        notes_list = cursor.fetchall()
        
        cursor.execute("SELECT * FROM appointments WHERE patient_id = ? ORDER BY appointment_datetime DESC", (patient_real_id,))
        all_appointments_list = cursor.fetchall()
        
        cursor.execute("SELECT * FROM appointments WHERE patient_id = ? AND appointment_datetime >= date('now') ORDER BY appointment_datetime ASC LIMIT 1", (patient_real_id,))
        next_appointment = cursor.fetchone()

        cursor.execute("SELECT * FROM prescriptions WHERE patient_id = ? ORDER BY prescription_date DESC", (patient_real_id,))
        prescriptions_list = cursor.fetchall()
        
        cursor.execute("SELECT * FROM radiology_uploads WHERE patient_id = ? ORDER BY upload_date DESC", (patient_real_id,))
        xrays_list = cursor.fetchall()
        
        cursor.execute("SELECT * FROM risk_assessment WHERE patient_id = ? ORDER BY score_date DESC LIMIT 1", (patient_real_id,))
        risk_score = cursor.fetchone()
        
        # *** جلب سجلات تقييم الخدمة ***
        cursor.execute("SELECT * FROM service_reviews WHERE patient_id = ? ORDER BY review_date DESC", (patient_real_id,))
        service_reviews = cursor.fetchall()

    conn.close()

    return render_template('my_portal.html', 
                           patient=patient_data, 
                           notes=notes_list,
                           appointments=all_appointments_list,
                           next_appointment=next_appointment, 
                           prescriptions=prescriptions_list,
                           xrays=xrays_list,
                           risk_score=risk_score,
                           service_reviews=service_reviews)

# --- 20. مسار تسجيل الخروج (للجميع) ---
@app.route('/logout')
def logout():
    session.clear() 
    flash('You have been logged out successfully', 'success')
    return redirect(url_for('show_login_page'))

# --- 21. كود التشغيل ---
if __name__ == '__main__':
    app.run(debug=True)