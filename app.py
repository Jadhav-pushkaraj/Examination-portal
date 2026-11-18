import os
from datetime import datetime, date, time
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from models import db, User, ExaminerProfile, Course, Examination, ExaminationRubric, ExaminationSlot, Booking, EvaluationScore

app = Flask(__name__)
app.config['SECRET_KEY'] = 'emp-mad1-secret-key-2026'

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.join(BASE_DIR, 'database.sqlite3')}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def to_date(val):
    try:
        return datetime.strptime(val, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None

def to_time(val):
    try:
        return datetime.strptime(val, '%H:%M').time()
    except (ValueError, TypeError):
        return None

def admin_required(f):
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if current_user.role != 'admin':
            flash('Access denied. Administrator privileges required.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

def examiner_required(f):
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if current_user.role != 'examiner':
            flash('Access denied. Examiner privileges required.', 'danger')
            return redirect(url_for('index'))
        if not current_user.is_approved:
            flash('Your account is awaiting Admin approval before you can access examiner features.', 'warning')
            return redirect(url_for('index'))
        if not current_user.is_active:
            flash('Your examiner account has been deactivated. Please contact the administrator.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

def student_required(f):
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if current_user.role != 'student':
            flash('Access denied. Student privileges required.', 'danger')
            return redirect(url_for('index'))
        if not current_user.is_active:
            flash('Your student account is inactive. Please contact the administrator.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
        elif current_user.role == 'examiner':
            return redirect(url_for('examiner_dashboard'))
        return redirect(url_for('student_dashboard'))

    if request.method == 'POST':
        identifier = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = User.query.filter((User.username == identifier) | (User.email == identifier)).first()
        if not user or not user.check_password(password):
            flash('Invalid username/email or password.', 'danger')
            return render_template('login.html')

        if not user.is_active:
            flash('This account is deactivated. Please contact the administrator.', 'danger')
            return render_template('login.html')

        if user.role == 'examiner' and not user.is_approved:
            flash('Your registration is pending Admin approval. You can log in once approved.', 'warning')
            return render_template('login.html')

        login_user(user)
        flash(f'Welcome back, {user.full_name}!', 'success')

        if user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
        elif user.role == 'examiner':
            return redirect(url_for('examiner_dashboard'))
        return redirect(url_for('student_dashboard'))

    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        role = request.form.get('role', 'student').strip().lower()
        full_name = request.form.get('full_name', '').strip()
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if role not in ['student', 'examiner']:
            flash('Invalid role selected.', 'danger')
            return render_template('register.html')

        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')

        if len(password) < 6:
            flash('Password must be at least 6 characters long.', 'danger')
            return render_template('register.html')

        if User.query.filter_by(username=username).first():
            flash('Username is already taken. Please choose another.', 'warning')
            return render_template('register.html')

        if User.query.filter_by(email=email).first():
            flash('Email is already registered. Please login or use a different email.', 'warning')
            return render_template('register.html')

        new_user = User(
            username=username,
            email=email,
            full_name=full_name,
            role=role,
            is_approved=(role == 'student'),
            is_active=True
        )
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.flush()

        if role == 'examiner':
            dept = request.form.get('department', '').strip() or 'Academics'
            phone = request.form.get('contact_number', '').strip()
            qual = request.form.get('qualification', '').strip()

            profile = ExaminerProfile(
                user_id=new_user.id,
                department=dept,
                contact_number=phone,
                qualification=qual,
                status='Pending'
            )
            db.session.add(profile)
            db.session.commit()
            flash('Examiner registration submitted successfully! Awaiting Admin approval before you can log in.', 'info')
            return redirect(url_for('login'))

        db.session.commit()
        flash('Registration successful! You can now log in with your credentials.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('login'))

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    total_courses = Course.query.count()
    total_examinations = Examination.query.count()
    total_examiners = User.query.filter_by(role='examiner').count()
    total_students = User.query.filter_by(role='student').count()
    total_slots = ExaminationSlot.query.count()
    total_bookings = Booking.query.count()
    pending_examiners_count = User.query.filter_by(role='examiner', is_approved=False).count()

    recent_bookings = Booking.query.order_by(Booking.booking_date.desc()).limit(8).all()
    active_exams = Examination.query.order_by(Examination.created_at.desc()).limit(5).all()

    return render_template(
        'admin/dashboard.html',
        total_courses=total_courses,
        total_examinations=total_examinations,
        total_examiners=total_examiners,
        total_students=total_students,
        total_slots=total_slots,
        total_bookings=total_bookings,
        pending_examiners_count=pending_examiners_count,
        recent_bookings=recent_bookings,
        active_exams=active_exams
    )

@app.route('/admin/courses', methods=['GET', 'POST'])
@admin_required
def admin_courses():
    if request.method == 'POST':
        code = request.form.get('course_code', '').strip().upper()
        name = request.form.get('course_name', '').strip()
        desc = request.form.get('description', '').strip()
        status = request.form.get('status', 'Active')

        if not code or not name:
            flash('Course Code and Course Name are required.', 'danger')
        elif Course.query.filter_by(course_code=code).first():
            flash(f'Course code {code} already exists.', 'warning')
        else:
            db.session.add(Course(course_code=code, course_name=name, description=desc, status=status))
            db.session.commit()
            flash('Course created successfully!', 'success')
        return redirect(url_for('admin_courses'))

    courses = Course.query.order_by(Course.created_at.desc()).all()
    return render_template('admin/courses.html', courses=courses)

@app.route('/admin/courses/edit/<int:course_id>', methods=['POST'])
@admin_required
def admin_edit_course(course_id):
    course = db.session.get(Course, course_id)
    if course:
        course.course_name = request.form.get('course_name', '').strip()
        course.description = request.form.get('description', '').strip()
        course.status = request.form.get('status', 'Active')
        db.session.commit()
        flash(f'Course {course.course_code} updated successfully!', 'success')
    return redirect(url_for('admin_courses'))

@app.route('/admin/courses/delete/<int:course_id>', methods=['POST'])
@admin_required
def admin_delete_course(course_id):
    course = db.session.get(Course, course_id)
    if course:
        code = course.course_code
        db.session.delete(course)
        db.session.commit()
        flash(f'Course {code} deleted successfully.', 'info')
    return redirect(url_for('admin_courses'))

@app.route('/admin/examinations', methods=['GET', 'POST'])
@admin_required
def admin_examinations():
    if request.method == 'POST':
        f = request.form
        d_cs = to_date(f.get('slot_creation_start_date'))
        d_ce = to_date(f.get('slot_creation_end_date'))
        d_bs = to_date(f.get('slot_booking_start_date'))
        d_be = to_date(f.get('slot_booking_end_date'))

        if not all([d_cs, d_ce, d_bs, d_be]) or d_cs > d_ce or d_bs > d_be:
            flash('Invalid date range or format provided.', 'danger')
        else:
            exam = Examination(
                course_id=int(f.get('course_id')),
                name=f.get('name', '').strip(),
                exam_type=f.get('exam_type', 'Viva'),
                duration_minutes=int(f.get('duration_minutes', 30)),
                max_marks=float(f.get('max_marks', 100.0)),
                slot_creation_start_date=d_cs,
                slot_creation_end_date=d_ce,
                slot_booking_start_date=d_bs,
                slot_booking_end_date=d_be,
                status=f.get('status', 'Draft')
            )
            db.session.add(exam)
            db.session.commit()
            flash('Examination created successfully!', 'success')
        return redirect(url_for('admin_examinations'))

    examinations = Examination.query.order_by(Examination.created_at.desc()).all()
    courses = Course.query.filter_by(status='Active').all()
    return render_template('admin/examinations.html', examinations=examinations, courses=courses)

@app.route('/admin/examinations/edit/<int:exam_id>', methods=['POST'])
@admin_required
def admin_edit_examination(exam_id):
    exam = db.session.get(Examination, exam_id)
    if exam:
        f = request.form
        d_cs = to_date(f.get('slot_creation_start_date'))
        d_ce = to_date(f.get('slot_creation_end_date'))
        d_bs = to_date(f.get('slot_booking_start_date'))
        d_be = to_date(f.get('slot_booking_end_date'))

        if not all([d_cs, d_ce, d_bs, d_be]):
            flash('Invalid timeline dates submitted.', 'danger')
        else:
            exam.name = f.get('name', '').strip()
            exam.exam_type = f.get('exam_type', 'Viva')
            exam.duration_minutes = int(f.get('duration_minutes', 30))
            exam.max_marks = float(f.get('max_marks', 100.0))
            exam.status = f.get('status', exam.status)
            exam.slot_creation_start_date = d_cs
            exam.slot_creation_end_date = d_ce
            exam.slot_booking_start_date = d_bs
            exam.slot_booking_end_date = d_be
            db.session.commit()
            flash(f'Examination "{exam.name}" updated successfully!', 'success')
    return redirect(url_for('admin_examinations'))

@app.route('/admin/examinations/delete/<int:exam_id>', methods=['POST'])
@admin_required
def admin_delete_examination(exam_id):
    exam = db.session.get(Examination, exam_id)
    if exam:
        name = exam.name
        db.session.delete(exam)
        db.session.commit()
        flash(f'Examination "{name}" deleted successfully.', 'info')
    return redirect(url_for('admin_examinations'))

@app.route('/admin/examinations/set-status/<int:exam_id>/<string:new_status>', methods=['POST'])
@admin_required
def admin_set_examination_status(exam_id, new_status):
    exam = db.session.get(Examination, exam_id)
    if exam and new_status in ['Draft', 'Slot Creation', 'Booking Open', 'Closed', 'Completed']:
        exam.status = new_status
        db.session.commit()
        flash(f'Examination "{exam.name}" status updated to "{new_status}".', 'success')
    else:
        flash('Invalid status provided.', 'danger')
    return redirect(url_for('admin_examinations'))

@app.route('/admin/examinations/<int:exam_id>/rubrics', methods=['GET', 'POST'])
@admin_required
def admin_examination_rubrics(exam_id):
    exam = db.session.get(Examination, exam_id)
    if not exam:
        flash('Examination not found.', 'danger')
        return redirect(url_for('admin_examinations'))

    if request.method == 'POST':
        c_name = request.form.get('criterion_name', '').strip()
        m_marks = request.form.get('max_marks', 0.0, type=float)
        wt = request.form.get('weightage', 100.0, type=float)
        desc = request.form.get('description', '').strip()

        if not c_name or m_marks <= 0:
            flash('Please enter a valid criterion name and positive maximum marks.', 'danger')
        else:
            db.session.add(ExaminationRubric(examination_id=exam_id, criterion_name=c_name, max_marks=m_marks, weightage=wt, description=desc))
            db.session.commit()
            flash('Rubric criterion added successfully!', 'success')
        return redirect(url_for('admin_examination_rubrics', exam_id=exam_id))

    rubrics = ExaminationRubric.query.filter_by(examination_id=exam_id).all()
    return render_template('admin/rubrics.html', exam=exam, rubrics=rubrics)

@app.route('/admin/rubrics/delete/<int:rubric_id>', methods=['POST'])
@admin_required
def admin_delete_rubric(rubric_id):
    rubric = db.session.get(ExaminationRubric, rubric_id)
    if rubric:
        exam_id = rubric.examination_id
        db.session.delete(rubric)
        db.session.commit()
        flash('Rubric criterion removed successfully.', 'info')
        return redirect(url_for('admin_examination_rubrics', exam_id=exam_id))
    return redirect(url_for('admin_examinations'))

@app.route('/admin/examiners', methods=['GET', 'POST'])
@admin_required
def admin_examiners():
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', 'examiner123')
        dept = request.form.get('department', '').strip() or 'Academics'
        contact = request.form.get('contact_number', '').strip()
        qual = request.form.get('qualification', '').strip()

        if User.query.filter_by(username=username).first() or User.query.filter_by(email=email).first():
            flash('Username or Email already registered.', 'warning')
        else:
            user = User(username=username, email=email, full_name=full_name, role='examiner', is_approved=True, is_active=True)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()

            profile = ExaminerProfile(user_id=user.id, department=dept, contact_number=contact, qualification=qual, status='Approved')
            db.session.add(profile)
            db.session.commit()
            flash(f'Examiner {full_name} added and approved successfully!', 'success')
        return redirect(url_for('admin_examiners'))

    examiners = User.query.filter_by(role='examiner').order_by(User.created_at.desc()).all()
    return render_template('admin/examiners.html', examiners=examiners)

@app.route('/admin/examiners/approve/<int:user_id>', methods=['POST'])
@admin_required
def admin_approve_examiner(user_id):
    user = db.session.get(User, user_id)
    if user and user.role == 'examiner':
        user.is_approved = True
        if user.examiner_profile:
            user.examiner_profile.status = 'Approved'
        db.session.commit()
        flash(f'Examiner {user.full_name} has been approved successfully!', 'success')
    return redirect(url_for('admin_examiners'))

@app.route('/admin/examiners/toggle-active/<int:user_id>', methods=['POST'])
@admin_required
def admin_toggle_examiner_active(user_id):
    user = db.session.get(User, user_id)
    if user and user.role == 'examiner':
        user.is_active = not user.is_active
        status_str = "activated" if user.is_active else "deactivated"
        if user.examiner_profile:
            user.examiner_profile.status = 'Approved' if user.is_active else 'Deactivated'
        db.session.commit()
        flash(f'Examiner {user.full_name} has been {status_str}.', 'info')
    return redirect(url_for('admin_examiners'))

@app.route('/admin/slots')
@admin_required
def admin_slots():
    slots = ExaminationSlot.query.order_by(ExaminationSlot.date.desc(), ExaminationSlot.start_time.asc()).all()
    examiners = User.query.filter_by(role='examiner', is_approved=True, is_active=True).all()
    return render_template('admin/slots.html', slots=slots, examiners=examiners)

@app.route('/admin/slots/reassign/<int:slot_id>', methods=['POST'])
@admin_required
def admin_reassign_slot(slot_id):
    slot = db.session.get(ExaminationSlot, slot_id)
    new_examiner_id = request.form.get('examiner_id', type=int)
    examiner = db.session.get(User, new_examiner_id)

    if not slot or not examiner or examiner.role != 'examiner' or not examiner.is_approved:
        flash('Invalid examiner chosen for reassignment.', 'danger')
    else:
        slot.examiner_id = new_examiner_id
        db.session.commit()
        flash(f'Slot #{slot.id} has been reassigned to {examiner.full_name}.', 'success')
    return redirect(url_for('admin_slots'))

@app.route('/admin/bookings')
@admin_required
def admin_bookings():
    query = request.args.get('q', '').strip()
    status_filter = request.args.get('status', '').strip()

    bookings_query = Booking.query.join(User, Booking.student_id == User.id)\
                                  .join(ExaminationSlot, Booking.slot_id == ExaminationSlot.id)\
                                  .join(Examination, ExaminationSlot.examination_id == Examination.id)

    if query:
        bookings_query = bookings_query.filter(
            (User.username.ilike(f'%{query}%')) |
            (User.full_name.ilike(f'%{query}%')) |
            (Examination.name.ilike(f'%{query}%'))
        )
    if status_filter:
        bookings_query = bookings_query.filter(Booking.status == status_filter)

    bookings = bookings_query.order_by(Booking.booking_date.desc()).all()
    available_slots = ExaminationSlot.query.filter(ExaminationSlot.available_seats > 0).all()
    return render_template('admin/bookings.html', bookings=bookings, available_slots=available_slots, query=query, status_filter=status_filter)

@app.route('/admin/bookings/reschedule/<int:booking_id>', methods=['POST'])
@admin_required
def admin_reschedule_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    new_slot = db.session.get(ExaminationSlot, request.form.get('new_slot_id', type=int))

    if not booking or not new_slot:
        flash('Invalid booking or slot selected.', 'danger')
    elif new_slot.available_seats <= 0:
        flash('Target slot is already full.', 'warning')
    else:
        old_slot = booking.slot
        old_slot.available_seats += 1
        if old_slot.status == 'Full':
            old_slot.status = 'Available'

        new_slot.available_seats -= 1
        if new_slot.available_seats <= 0:
            new_slot.status = 'Full'

        booking.slot_id = new_slot.id
        booking.status = 'Booked'
        db.session.commit()
        flash(f'Booking #{booking.id} rescheduled to slot #{new_slot.id} ({new_slot.date} {new_slot.start_time}).', 'success')
    return redirect(url_for('admin_bookings'))

@app.route('/admin/search')
@admin_required
def admin_search():
    keyword = request.args.get('keyword', '').strip()
    if not keyword:
        return redirect(url_for('admin_dashboard'))

    students = User.query.filter(User.role == 'student', (User.username.ilike(f'%{keyword}%')) | (User.full_name.ilike(f'%{keyword}%')) | (User.email.ilike(f'%{keyword}%'))).all()
    examiners = User.query.filter(User.role == 'examiner', (User.username.ilike(f'%{keyword}%')) | (User.full_name.ilike(f'%{keyword}%')) | (User.email.ilike(f'%{keyword}%'))).all()
    examinations = Examination.query.filter(Examination.name.ilike(f'%{keyword}%')).all()
    return render_template('admin/search_results.html', keyword=keyword, students=students, examiners=examiners, examinations=examinations)

@app.route('/examiner/dashboard')
@examiner_required
def examiner_dashboard():
    my_slots = ExaminationSlot.query.filter_by(examiner_id=current_user.id).all()
    slot_ids = [s.id for s in my_slots]

    total_slots = len(my_slots)
    total_bookings = Booking.query.filter(Booking.slot_id.in_(slot_ids)).count() if slot_ids else 0
    pending_evaluations = Booking.query.filter(Booking.slot_id.in_(slot_ids), Booking.status == 'Booked').count() if slot_ids else 0
    completed_evaluations = Booking.query.filter(Booking.slot_id.in_(slot_ids), Booking.status == 'Completed').count() if slot_ids else 0

    examinations = Examination.query.filter(Examination.status.in_(['Slot Creation', 'Booking Open'])).all()
    recent_students = Booking.query.filter(Booking.slot_id.in_(slot_ids)).order_by(Booking.booking_date.desc()).limit(5).all() if slot_ids else []

    return render_template(
        'examiner/dashboard.html',
        total_slots=total_slots,
        total_bookings=total_bookings,
        pending_evaluations=pending_evaluations,
        completed_evaluations=completed_evaluations,
        examinations=examinations,
        recent_students=recent_students
    )

@app.route('/examiner/slots', methods=['GET', 'POST'])
@examiner_required
def examiner_slots():
    today = date.today()

    if request.method == 'POST':
        exam = db.session.get(Examination, request.form.get('examination_id', type=int))
        s_date = to_date(request.form.get('date'))
        s_time = to_time(request.form.get('start_time'))
        e_time = to_time(request.form.get('end_time'))
        capacity = request.form.get('capacity', 1, type=int)

        if not exam:
            flash('Examination not found.', 'danger')
        elif not (exam.status == 'Slot Creation' or (exam.slot_creation_start_date <= today <= exam.slot_creation_end_date)):
            flash(f'Slot creation is closed for "{exam.name}". Active period was {exam.slot_creation_start_date} to {exam.slot_creation_end_date}.', 'danger')
        elif not s_date or not s_time or not e_time or s_time >= e_time or capacity < 1:
            flash('Invalid date, time, or capacity submitted.', 'danger')
        else:
            slot = ExaminationSlot(
                examination_id=exam.id,
                examiner_id=current_user.id,
                date=s_date,
                start_time=s_time,
                end_time=e_time,
                capacity=capacity,
                available_seats=capacity,
                status='Available'
            )
            db.session.add(slot)
            db.session.commit()
            flash('Examination slot created successfully!', 'success')
        return redirect(url_for('examiner_slots'))

    slots = ExaminationSlot.query.filter_by(examiner_id=current_user.id).order_by(ExaminationSlot.date.desc(), ExaminationSlot.start_time.asc()).all()
    examinations = Examination.query.filter(
        (Examination.status == 'Slot Creation') |
        ((Examination.slot_creation_start_date <= today) & (today <= Examination.slot_creation_end_date))
    ).all()
    return render_template('examiner/slots.html', slots=slots, examinations=examinations, today=today)

@app.route('/examiner/slots/delete/<int:slot_id>', methods=['POST'])
@examiner_required
def examiner_delete_slot(slot_id):
    slot = db.session.get(ExaminationSlot, slot_id)
    if not slot or slot.examiner_id != current_user.id:
        flash('Slot not found or unauthorized.', 'danger')
    elif Booking.query.filter(Booking.slot_id == slot.id, Booking.status == 'Booked').count() > 0:
        flash('Cannot delete slot: students have already booked this slot!', 'danger')
    else:
        db.session.delete(slot)
        db.session.commit()
        flash('Examination slot removed successfully.', 'info')
    return redirect(url_for('examiner_slots'))

@app.route('/examiner/students')
@examiner_required
def examiner_students():
    my_slots = ExaminationSlot.query.filter_by(examiner_id=current_user.id).all()
    slot_ids = [s.id for s in my_slots]
    bookings = Booking.query.filter(Booking.slot_id.in_(slot_ids)).order_by(Booking.status.asc(), Booking.booking_date.desc()).all() if slot_ids else []
    return render_template('examiner/students.html', bookings=bookings)

@app.route('/examiner/evaluate/<int:booking_id>', methods=['GET', 'POST'])
@examiner_required
def examiner_evaluate(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking or booking.slot.examiner_id != current_user.id:
        flash('Booking not found or not assigned to you.', 'danger')
        return redirect(url_for('examiner_students'))

    exam = booking.slot.examination
    rubrics = exam.rubrics

    if request.method == 'POST':
        EvaluationScore.query.filter_by(booking_id=booking.id).delete()
        total = 0.0

        for r in rubrics:
            val = request.form.get(f'rubric_{r.id}', 0.0, type=float)
            if val < 0 or val > r.max_marks:
                flash(f'Marks for "{r.criterion_name}" must be between 0 and {r.max_marks}.', 'danger')
                return render_template('examiner/evaluate.html', booking=booking, exam=exam, rubrics=rubrics)
            db.session.add(EvaluationScore(booking_id=booking.id, rubric_id=r.id, marks_obtained=val))
            total += val

        booking.total_marks = total
        booking.remarks = request.form.get('remarks', '').strip()
        booking.status = 'Completed'
        booking.evaluated_at = datetime.utcnow()
        db.session.commit()
        flash(f'Evaluation submitted successfully! Total Marks: {total}/{exam.max_marks}', 'success')
        return redirect(url_for('examiner_students'))

    existing_scores = {s.rubric_id: s.marks_obtained for s in booking.scores}
    return render_template('examiner/evaluate.html', booking=booking, exam=exam, rubrics=rubrics, existing_scores=existing_scores)

@app.route('/examiner/profile', methods=['GET', 'POST'])
@examiner_required
def examiner_profile():
    profile = current_user.examiner_profile
    if request.method == 'POST':
        current_user.full_name = request.form.get('full_name', '').strip()
        current_user.email = request.form.get('email', '').strip().lower()
        if profile:
            profile.department = request.form.get('department', '').strip()
            profile.contact_number = request.form.get('contact_number', '').strip()
            profile.qualification = request.form.get('qualification', '').strip()
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('examiner_profile'))
    return render_template('examiner/profile.html', profile=profile)

@app.route('/student/dashboard')
@student_required
def student_dashboard():
    upcoming_bookings = Booking.query.filter_by(student_id=current_user.id, status='Booked').all()
    completed_bookings = Booking.query.filter_by(student_id=current_user.id, status='Completed').all()
    open_exams = Examination.query.filter(Examination.status == 'Booking Open').all()

    return render_template(
        'student/dashboard.html',
        upcoming_bookings=upcoming_bookings,
        completed_bookings=completed_bookings,
        open_exams=open_exams
    )

@app.route('/student/examinations')
@student_required
def student_examinations():
    query = request.args.get('q', '').strip()
    exam_type = request.args.get('type', '').strip()

    exams_query = Examination.query.join(Course)
    if query:
        exams_query = exams_query.filter(
            (Examination.name.ilike(f'%{query}%')) |
            (Course.course_name.ilike(f'%{query}%')) |
            (Course.course_code.ilike(f'%{query}%'))
        )
    if exam_type:
        exams_query = exams_query.filter(Examination.exam_type == exam_type)

    examinations = exams_query.order_by(Examination.created_at.desc()).all()
    today = date.today()
    my_active_bookings = Booking.query.join(ExaminationSlot).filter(Booking.student_id == current_user.id, Booking.status == 'Booked').all()
    booked_exam_ids = {b.slot.examination_id for b in my_active_bookings}

    return render_template('student/examinations.html', examinations=examinations, booked_exam_ids=booked_exam_ids, query=query, exam_type=exam_type, today=today)

@app.route('/student/examinations/<int:exam_id>/slots')
@student_required
def student_exam_slots(exam_id):
    exam = db.session.get(Examination, exam_id)
    if not exam:
        flash('Examination not found.', 'danger')
        return redirect(url_for('student_examinations'))

    today = date.today()
    is_booking_open = (exam.status == 'Booking Open') or (exam.slot_booking_start_date <= today <= exam.slot_booking_end_date)
    existing_booking = Booking.query.join(ExaminationSlot).filter(Booking.student_id == current_user.id, Booking.status == 'Booked', ExaminationSlot.examination_id == exam.id).first()
    available_slots = ExaminationSlot.query.filter_by(examination_id=exam.id, status='Available').order_by(ExaminationSlot.date.asc(), ExaminationSlot.start_time.asc()).all()

    return render_template('student/book_slot.html', exam=exam, is_booking_open=is_booking_open, existing_booking=existing_booking, available_slots=available_slots, today=today)

@app.route('/student/book/<int:slot_id>', methods=['POST'])
@student_required
def student_book_slot(slot_id):
    slot = db.session.get(ExaminationSlot, slot_id)
    if not slot:
        flash('Slot not found.', 'danger')
        return redirect(url_for('student_examinations'))

    exam = slot.examination
    today = date.today()
    is_booking_open = (exam.status == 'Booking Open') or (exam.slot_booking_start_date <= today <= exam.slot_booking_end_date)
    if not is_booking_open:
        flash(f'Slot booking is closed for this examination ({exam.slot_booking_start_date} to {exam.slot_booking_end_date}).', 'danger')
        return redirect(url_for('student_exam_slots', exam_id=exam.id))

    existing = Booking.query.join(ExaminationSlot).filter(Booking.student_id == current_user.id, Booking.status == 'Booked', ExaminationSlot.examination_id == exam.id).first()
    if existing:
        flash('You have already booked an active slot for this examination!', 'warning')
        return redirect(url_for('student_dashboard'))

    if slot.available_seats <= 0 or slot.status != 'Available':
        flash('This examination slot is full or unavailable.', 'danger')
        return redirect(url_for('student_exam_slots', exam_id=exam.id))

    slot.available_seats -= 1
    if slot.available_seats <= 0:
        slot.status = 'Full'

    booking = Booking(student_id=current_user.id, slot_id=slot.id, status='Booked')
    db.session.add(booking)
    db.session.commit()
    flash(f'Successfully booked examination slot for {exam.name} on {slot.date} at {slot.start_time}!', 'success')
    return redirect(url_for('student_dashboard'))

@app.route('/student/cancel/<int:booking_id>', methods=['POST'])
@student_required
def student_cancel_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking or booking.student_id != current_user.id:
        flash('Booking record not found.', 'danger')
        return redirect(url_for('student_history'))

    if booking.status != 'Booked':
        flash('Only active booked slots can be cancelled.', 'warning')
        return redirect(url_for('student_history'))

    exam = booking.slot.examination
    today = date.today()
    if today > exam.slot_booking_end_date:
        flash('Cannot cancel booking: the slot booking deadline has already passed.', 'danger')
        return redirect(url_for('student_history'))

    slot = booking.slot
    slot.available_seats += 1
    if slot.status == 'Full':
        slot.status = 'Available'

    booking.status = 'Cancelled'
    db.session.commit()
    flash('Your examination booking has been cancelled and the slot has been released.', 'info')
    return redirect(url_for('student_history'))

@app.route('/student/history')
@student_required
def student_history():
    bookings = Booking.query.filter_by(student_id=current_user.id).order_by(Booking.booking_date.desc()).all()
    today = date.today()
    return render_template('student/history.html', bookings=bookings, today=today)

@app.route('/student/scorecard/<int:booking_id>')
@student_required
def student_scorecard(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking or booking.student_id != current_user.id:
        flash('Scorecard not found.', 'danger')
        return redirect(url_for('student_history'))

    if booking.status != 'Completed':
        flash('Results have not been published yet for this examination.', 'warning')
        return redirect(url_for('student_history'))

    return render_template('student/scorecard.html', booking=booking)

@app.route('/student/profile', methods=['GET', 'POST'])
@student_required
def student_profile():
    if request.method == 'POST':
        current_user.full_name = request.form.get('full_name', '').strip()
        current_user.email = request.form.get('email', '').strip().lower()
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('student_profile'))
    return render_template('student/profile.html')

@app.route('/api/examinations', methods=['GET'])
def api_examinations():
    exams = Examination.query.all()
    data = []
    for e in exams:
        data.append({
            'id': e.id,
            'name': e.name,
            'course_code': e.course.course_code,
            'course_name': e.course.course_name,
            'exam_type': e.exam_type,
            'duration_minutes': e.duration_minutes,
            'max_marks': e.max_marks,
            'slot_creation_start': str(e.slot_creation_start_date),
            'slot_creation_end': str(e.slot_creation_end_date),
            'slot_booking_start': str(e.slot_booking_start_date),
            'slot_booking_end': str(e.slot_booking_end_date),
            'status': e.status
        })
    return jsonify(data)

@app.route('/api/examinations/<int:exam_id>', methods=['GET'])
def api_examination_detail(exam_id):
    e = db.session.get(Examination, exam_id)
    if not e:
        return jsonify({'error': 'Examination not found'}), 404

    rubrics = [{'id': r.id, 'criterion': r.criterion_name, 'max_marks': r.max_marks, 'weightage': r.weightage} for r in e.rubrics]
    return jsonify({
        'id': e.id,
        'name': e.name,
        'course': e.course.course_name,
        'exam_type': e.exam_type,
        'max_marks': e.max_marks,
        'status': e.status,
        'rubrics': rubrics
    })

@app.route('/api/slots', methods=['GET'])
def api_slots():
    exam_id = request.args.get('exam_id', type=int)
    slots_query = ExaminationSlot.query
    if exam_id:
        slots_query = slots_query.filter_by(examination_id=exam_id)

    slots = slots_query.all()
    data = []
    for s in slots:
        data.append({
            'id': s.id,
            'examination_id': s.examination_id,
            'examination_name': s.examination.name,
            'examiner_name': s.examiner.full_name,
            'date': str(s.date),
            'start_time': str(s.start_time),
            'end_time': str(s.end_time),
            'capacity': s.capacity,
            'available_seats': s.available_seats,
            'status': s.status
        })
    return jsonify(data)

@app.route('/api/bookings', methods=['GET'])
@login_required
def api_bookings():
    if current_user.role == 'admin':
        bookings = Booking.query.all()
    elif current_user.role == 'examiner':
        my_slot_ids = [s.id for s in current_user.examiner_slots]
        bookings = Booking.query.filter(Booking.slot_id.in_(my_slot_ids)).all()
    else:
        bookings = Booking.query.filter_by(student_id=current_user.id).all()

    data = []
    for b in bookings:
        data.append({
            'id': b.id,
            'student_id': b.student_id,
            'student_name': b.student.full_name,
            'examination': b.slot.examination.name,
            'slot_date': str(b.slot.date),
            'slot_time': f"{b.slot.start_time} - {b.slot.end_time}",
            'status': b.status,
            'total_marks': b.total_marks,
            'remarks': b.remarks
        })
    return jsonify(data)

with app.app_context():
    db.create_all()
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@portal.iitm.ac.in',
            full_name='Portal Administrator',
            role='admin',
            is_approved=True,
            is_active=True
        )
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5000)
