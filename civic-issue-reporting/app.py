from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from flask_pymongo import PyMongo
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from bson.objectid import ObjectId
import os
import random
import uuid
from werkzeug.utils import secure_filename
import base64
from bson import json_util
import json
from flask_mail import Mail, Message
import threading
import certifi

app = Flask(__name__)
app.secret_key = "civic_issue_reporting_secret_key_2024"

# Email Configuration
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 465
app.config['MAIL_USERNAME'] = 'civicadmin@gmail.com'
app.config['MAIL_PASSWORD'] = 'sfkqrlkbdnuxyvaj'
app.config['MAIL_DEFAULT_SENDER'] = 'civicadmin@gmail.com'
app.config['MAIL_USE_TLS'] = False
app.config['MAIL_USE_SSL'] = True
mail = Mail(app)

def send_async_email(app, msg):
    with app.app_context():
        try:
            print(f"Attempting to send async email to {msg.recipients}...")
            mail.send(msg)
            print("Async email sent successfully!")
        except Exception as e:
            print(f"Error sending email: {e}")

# MongoDB Configuration
app.config["MONGO_URI"] = "mongodb+srv://user123:user123@cluster0.cqfi6cw.mongodb.net/civic_issues_db?retryWrites=true&w=majority&appName=Cluster0"
mongo = PyMongo(app, tlsCAFile=certifi.where())

# Collections
users_collection = mongo.db.users
complaints_collection = mongo.db.complaints
notifications_collection = mongo.db.notifications

# Helper function to convert ObjectId to string
def parse_json(data):
    return json.loads(json_util.dumps(data))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        try:
            name = request.form['name']
            email = request.form['email']
            password = request.form['password']
            
            # Check if user already exists
            existing_user = users_collection.find_one({'email': email})
            if existing_user:
                return render_template('register.html', error='Email already registered!')
            
            # Create new user
            hashed_password = generate_password_hash(password)
            user = {
                'name': name,
                'email': email,
                'password': hashed_password,
                'created_at': datetime.now(),
                'total_complaints': 0,
                'pending_complaints': 0,
                'resolved_complaints': 0,
                'role': 'citizen'  # citizen or admin
            }
            
            users_collection.insert_one(user)
            
            # Create welcome notification
            notification = {
                'user_email': email,
                'message': 'Welcome to Civic Issue Reporting System! Start reporting issues in your area.',
                'type': 'welcome',
                'created_at': datetime.now(),
                'read': False
            }
            notifications_collection.insert_one(notification)
            
            return redirect(url_for('login'))
        except Exception as e:
            return render_template('register.html', error=f'Registration failed: {str(e)}')
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        try:
            email = request.form['email']
            password = request.form['password']
            
            user = users_collection.find_one({'email': email})
            
            if user and check_password_hash(user['password'], password):
                session['user_email'] = user['email']
                session['user_name'] = user['name']
                session['user_role'] = user.get('role', 'citizen')
                
                # Update last login
                users_collection.update_one(
                    {'email': email},
                    {'$set': {'last_login': datetime.now()}}
                )
                
                # Send Login Email Notification
                try:
                    msg = Message("Login Alert: Civic Issue Reporting System",
                                  recipients=[user['email']])
                    msg.body = f"Hello {user['name']},\n\nWe detected a successful login to your account on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}.\n\nIf this was not you, please contact support immediately."
                    threading.Thread(target=send_async_email, args=(app, msg)).start()
                except Exception as e:
                    print(f"Failed to initiate login email: {e}")
                
                if session['user_role'] == 'admin':
                    return redirect(url_for('admin_dashboard'))
                return redirect(url_for('dashboard'))
            else:
                return render_template('login.html', error='Invalid email or password!')
        except Exception as e:
            return render_template('login.html', error=f'Login failed: {str(e)}')
    
    return render_template('login.html')

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        try:
            email = request.form['email']
            user = users_collection.find_one({'email': email})

            if user:
                # Generate 6-digit OTP
                otp = str(random.randint(100000, 999999))
                otp_expiry = datetime.now() + timedelta(minutes=15)

                # Save OTP to DB
                users_collection.update_one(
                    {'email': email},
                    {'$set': {
                        'reset_otp': otp,
                        'reset_otp_expiry': otp_expiry
                    }}
                )

                # Send OTP email
                msg = Message("Password Reset OTP - Civic Issue Reporting",
                              recipients=[email])
                msg.body = (
                    f"Hello {user['name']},\n\n"
                    f"Your password reset OTP is:\n\n"
                    f"  {otp}\n\n"
                    f"This code expires in 15 minutes.\n"
                    f"If you did not request this, please ignore this email."
                )
                threading.Thread(target=send_async_email, args=(app, msg)).start()

            # Store email in session to use on verify-otp page
            session['reset_email'] = email
            return redirect(url_for('verify_otp'))

        except Exception as e:
            return render_template('forgot_password.html', error=f'Failed: {str(e)}')

    return render_template('forgot_password.html')


@app.route('/verify-otp', methods=['GET', 'POST'])
def verify_otp():
    if 'reset_email' not in session:
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        try:
            entered_otp = request.form['otp'].strip()
            email = session['reset_email']

            user = users_collection.find_one({
                'email': email,
                'reset_otp': entered_otp,
                'reset_otp_expiry': {'$gt': datetime.now()}
            })

            if user:
                # OTP valid — allow password reset
                session['otp_verified'] = True
                return redirect(url_for('reset_password'))
            else:
                return render_template('verify_otp.html',
                                       error='Invalid or expired OTP. Please try again.')
        except Exception as e:
            return render_template('verify_otp.html', error=f'Error: {str(e)}')

    return render_template('verify_otp.html')


@app.route('/reset-password', methods=['GET', 'POST'])
def reset_password():
    if 'reset_email' not in session or not session.get('otp_verified'):
        return redirect(url_for('forgot_password'))

    if request.method == 'POST':
        try:
            password = request.form['password']
            confirm_password = request.form['confirm_password']
            email = session['reset_email']

            if password != confirm_password:
                return render_template('reset_password.html', error='Passwords do not match!')

            hashed_password = generate_password_hash(password)
            users_collection.update_one(
                {'email': email},
                {
                    '$set': {'password': hashed_password},
                    '$unset': {'reset_otp': "", 'reset_otp_expiry': ""}
                }
            )

            # Clear session flags
            session.pop('reset_email', None)
            session.pop('otp_verified', None)

            return render_template('login.html',
                                   error='Password reset successful! Please login.',
                                   success=True)
        except Exception as e:
            return render_template('reset_password.html', error=f'Failed: {str(e)}')

    return render_template('reset_password.html')

@app.route('/admin-login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        try:
            email = request.form['email']
            password = request.form['password']
            
            user = users_collection.find_one({'email': email})
            
            if user and user.get('role') == 'admin' and check_password_hash(user['password'], password):
                session['user_email'] = user['email']
                session['user_name'] = user['name']
                session['user_role'] = user['role']
                
                # Update last login
                users_collection.update_one(
                    {'email': email},
                    {'$set': {'last_login': datetime.now()}}
                )
                
                return redirect(url_for('admin_dashboard'))
            else:
                return render_template('admin_login.html', error='Invalid admin credentials!')
        except Exception as e:
            return render_template('admin_login.html', error=f'Admin login failed: {str(e)}')
    
    return render_template('admin_login.html')

@app.route('/dashboard')
def dashboard():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    
    user_email = session['user_email']
    
    # Get user statistics
    total_complaints = complaints_collection.count_documents({'user_email': user_email})
    pending_complaints = complaints_collection.count_documents({
        'user_email': user_email,
        'status': 'Pending'
    })
    in_progress_complaints = complaints_collection.count_documents({
        'user_email': user_email,
        'status': 'In Progress'
    })
    resolved_complaints = complaints_collection.count_documents({
        'user_email': user_email,
        'status': 'Resolved'
    })
    
    # Get recent complaints
    recent_complaints = list(complaints_collection.find(
        {'user_email': user_email}
    ).sort('created_at', -1).limit(5))
    
    # Get unread notifications
    notifications = list(notifications_collection.find({
        'user_email': user_email,
        'read': False
    }).sort('created_at', -1))
    
    stats = {
        'total': total_complaints,
        'pending': pending_complaints,
        'in_progress': in_progress_complaints,
        'resolved': resolved_complaints
    }
    
    return render_template('dashboard.html', 
                         user_name=session['user_name'],
                         stats=stats,
                         recent_complaints=recent_complaints,
                         notifications=notifications)

@app.route('/report-issue', methods=['GET', 'POST'])
def report_issue():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        try:
            # Get form data
            category = request.form['category']
            title = request.form['title']
            description = request.form['description']
            location = request.form['location']
            landmark = request.form.get('landmark', '')
            latitude = request.form.get('latitude')
            longitude = request.form.get('longitude')
            
            # Handle image upload (convert to base64 for storage)
            image_data = None
            if 'image' in request.files:
                image = request.files['image']
                if image.filename:
                    image_data = base64.b64encode(image.read()).decode('utf-8')
            
            # Generate complaint ID
            complaint_id = str(uuid.uuid4())[:8].upper()
            
            # Create complaint document
            complaint = {
                'complaint_id': complaint_id,
                'user_email': session['user_email'],
                'user_name': session['user_name'],
                'category': category,
                'title': title,
                'description': description,
                'location': location,
                'landmark': landmark,
                'latitude': float(latitude) if latitude else None,
                'longitude': float(longitude) if longitude else None,
                'image': image_data,
                'status': 'Pending',
                'created_at': datetime.now(),
                'updated_at': datetime.now(),
                'comments': [],
                'assigned_to': None,
                'resolution_date': None,
                'upvotes': 0,
                'priority': 'Medium'
            }
            
            complaints_collection.insert_one(complaint)
            
            # Update user statistics
            users_collection.update_one(
                {'email': session['user_email']},
                {
                    '$inc': {
                        'total_complaints': 1,
                        'pending_complaints': 1
                    }
                }
            )
            
            # Create notification
            notification = {
                'user_email': session['user_email'],
                'complaint_id': complaint_id,
                'message': f'Your complaint #{complaint_id} has been submitted successfully.',
                'type': 'complaint_submitted',
                'created_at': datetime.now(),
                'read': False
            }
            notifications_collection.insert_one(notification)
            
            # Send Email Notification to User
            try:
                msg = Message(f"Issue Reported: #{complaint_id} - {title}",
                              recipients=[session['user_email']])
                msg.body = f"Dear {session['user_name']},\n\nYour civic issue (Complaint ID: {complaint_id}) regarding '{title}' has been successfully reported to the admin dashboard and is currently Pending.\n\nThank you for bringing this to our attention!"
                mail.send(msg)
                print(f"User confirmation email sent to {session['user_email']}")
            except Exception as e:
                print(f"Failed to send user confirmation email: {e}")

            # Send Email Notification to Admin
            try:
                admin_email = app.config['MAIL_USERNAME']
                admin_msg = Message(f"New Issue Reported: #{complaint_id} - {category}",
                              recipients=[admin_email])
                admin_msg.body = f"Hello Admin,\n\nA new civic issue has been reported.\n\nComplaint ID: {complaint_id}\nCategory: {category}\nTitle: {title}\nLocation: {location}\nReported By: {session['user_name']} ({session['user_email']})\n\nPlease check the admin dashboard to review and assign a status."
                mail.send(admin_msg)
                print(f"Admin notification email sent to {admin_email}")
            except Exception as e:
                print(f"Failed to send admin notification email: {e}")
            
            return redirect(url_for('track_complaint', complaint_id=complaint_id))
            
        except Exception as e:
            return render_template('report_issue.html', error=f'Failed to submit complaint: {str(e)}')
    
    return render_template('report_issue.html')

@app.route('/view-complaints')
def view_complaints():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    
    # Get filter parameters
    status = request.args.get('status', 'all')
    category = request.args.get('category', 'all')
    
    query = {'user_email': session['user_email']}
    
    if status != 'all':
        query['status'] = status
    if category != 'all':
        query['category'] = category
    
    complaints = list(complaints_collection.find(query).sort('created_at', -1))
    
    return render_template('view_complaints.html', 
                         complaints=complaints,
                         current_status=status,
                         current_category=category)

@app.route('/track-complaint/<complaint_id>')
def track_complaint(complaint_id):
    if 'user_email' not in session:
        return redirect(url_for('login'))
    
    complaint = complaints_collection.find_one({
        'complaint_id': complaint_id,
        'user_email': session['user_email']
    })
    
    if not complaint:
        return redirect(url_for('view_complaints'))
    
    return render_template('track_complaint.html', complaint=complaint)

@app.route('/analytics')
def analytics():
    if 'user_email' not in session:
        return redirect(url_for('login'))

    # Redirect admin to their own analytics page
    if session.get('user_role') == 'admin':
        return redirect(url_for('admin_analytics'))

    user_email = session['user_email']

    # Category wise distribution
    category_stats = list(complaints_collection.aggregate([
        {'$match': {'user_email': user_email}},
        {'$group': {
            '_id': '$category',
            'count': {'$sum': 1}
        }}
    ]))

    # Status wise distribution
    status_stats = list(complaints_collection.aggregate([
        {'$match': {'user_email': user_email}},
        {'$group': {
            '_id': '$status',
            'count': {'$sum': 1}
        }}
    ]))

    # Monthly complaints
    monthly_stats = list(complaints_collection.aggregate([
        {'$match': {'user_email': user_email}},
        {
            '$group': {
                '_id': {
                    'year': {'$year': '$created_at'},
                    'month': {'$month': '$created_at'}
                },
                'count': {'$sum': 1}
            }
        },
        {'$sort': {'_id.year': -1, '_id.month': -1}}
    ]))

    return render_template('analytics.html',
                         category_stats=category_stats,
                         status_stats=status_stats,
                         monthly_stats=monthly_stats)


@app.route('/admin/analytics')
def admin_analytics():
    if 'user_email' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login'))

    # Category wise distribution — ALL complaints
    category_stats = list(complaints_collection.aggregate([
        {'$group': {'_id': '$category', 'count': {'$sum': 1}}}
    ]))

    # Status wise distribution — ALL complaints
    status_stats = list(complaints_collection.aggregate([
        {'$group': {'_id': '$status', 'count': {'$sum': 1}}}
    ]))

    # Monthly complaints — ALL complaints
    monthly_stats = list(complaints_collection.aggregate([
        {
            '$group': {
                '_id': {
                    'year': {'$year': '$created_at'},
                    'month': {'$month': '$created_at'}
                },
                'count': {'$sum': 1}
            }
        },
        {'$sort': {'_id.year': -1, '_id.month': -1}}
    ]))

    total_users = users_collection.count_documents({'role': 'citizen'})

    return render_template('admin_analytics.html',
                           category_stats=category_stats,
                           status_stats=status_stats,
                           monthly_stats=monthly_stats,
                           total_users=total_users)



@app.route('/profile')
def profile():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    
    user = users_collection.find_one({'email': session['user_email']})
    return render_template('profile.html', user=user)

@app.route('/update-profile', methods=['POST'])
def update_profile():
    if 'user_email' not in session:
        return redirect(url_for('login'))
    
    try:
        name = request.form['name']
        phone = request.form.get('phone', '')
        address = request.form.get('address', '')
        
        users_collection.update_one(
            {'email': session['user_email']},
            {'$set': {
                'name': name,
                'phone': phone,
                'address': address,
                'updated_at': datetime.now()
            }}
        )
        
        session['user_name'] = name
        return jsonify({'success': True, 'message': 'Profile updated successfully'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/mark-notification-read/<notification_id>')
def mark_notification_read(notification_id):
    if 'user_email' not in session:
        return redirect(url_for('login'))
    
    notifications_collection.update_one(
        {'_id': ObjectId(notification_id)},
        {'$set': {'read': True}}
    )
    
    return jsonify({'success': True})

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# Admin Routes
@app.route('/admin/dashboard')
def admin_dashboard():
    if 'user_email' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login'))
    
    # Get overall statistics
    total_complaints = complaints_collection.count_documents({})
    pending_complaints = complaints_collection.count_documents({'status': 'Pending'})
    in_progress_complaints = complaints_collection.count_documents({'status': 'In Progress'})
    resolved_complaints = complaints_collection.count_documents({'status': 'Resolved'})
    total_users = users_collection.count_documents({'role': 'citizen'})
    
    # Get all complaints
    recent_complaints = list(complaints_collection.find().sort('created_at', -1))
    
    stats = {
        'total_complaints': total_complaints,
        'pending_complaints': pending_complaints,
        'in_progress_complaints': in_progress_complaints,
        'resolved_complaints': resolved_complaints,
        'total_users': total_users
    }
    
    return render_template('admin_dashboard.html', stats=stats, recent_complaints=recent_complaints)

@app.route('/admin/update-complaint-status/<complaint_id>', methods=['POST'])
def update_complaint_status(complaint_id):
    if 'user_email' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login'))
    
    try:
        status = request.json['status']
        comment = request.json.get('comment', '')
        
        complaint = complaints_collection.find_one({'complaint_id': complaint_id})
        
        if complaint:
            # Update complaint
            complaints_collection.update_one(
                {'complaint_id': complaint_id},
                {
                    '$set': {
                        'status': status,
                        'updated_at': datetime.now(),
                        'resolution_date': datetime.now() if status == 'Resolved' else None
                    },
                    '$push': {
                        'comments': {
                            'text': comment,
                            'by': 'Admin',
                            'created_at': datetime.now()
                        }
                    }
                }
            )
            
            # Update user statistics
            if status == 'Resolved':
                users_collection.update_one(
                    {'email': complaint['user_email']},
                    {
                        '$inc': {
                            'pending_complaints': -1,
                            'resolved_complaints': 1
                        }
                    }
                )
            elif status == 'In Progress' and complaint['status'] == 'Pending':
                users_collection.update_one(
                    {'email': complaint['user_email']},
                    {
                        '$inc': {
                            'pending_complaints': -1
                        }
                    }
                )
            
            # Create notification for user
            notification = {
                'user_email': complaint['user_email'],
                'complaint_id': complaint_id,
                'message': f'Your complaint #{complaint_id} status has been updated to {status}.',
                'type': 'status_update',
                'created_at': datetime.now(),
                'read': False
            }
            notifications_collection.insert_one(notification)
            
            # Send Email Notification for Status Update
            try:
                msg = Message(f"Status Update on Complaint: #{complaint_id}",
                              recipients=[complaint['user_email']])
                msg.body = f"Hello,\n\nYour civic issue (Complaint ID: {complaint_id}) status has been updated by the Admin.\n\nNew Status: {status}\nAdmin Comment: {comment if comment else 'No comment provided.'}\n\nThank you."
                threading.Thread(target=send_async_email, args=(app, msg)).start()
            except Exception as e:
                print(f"Failed to initiate email sending for status update: {e}")
            
            return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/admin/mark-fake/<complaint_id>', methods=['POST'])
def admin_mark_fake(complaint_id):
    if 'user_email' not in session or session.get('user_role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    try:
        reason = request.json.get('reason', 'Fake complaint')
        complaint = complaints_collection.find_one({'complaint_id': complaint_id})
        
        if complaint:
            # Update complaint status to Fake
            complaints_collection.update_one(
                {'complaint_id': complaint_id},
                {
                    '$set': {
                        'status': 'Fake',
                        'updated_at': datetime.now()
                    },
                    '$push': {
                        'comments': {
                            'text': f"Reported as Fake. Reason: {reason}",
                            'by': 'Admin',
                            'created_at': datetime.now()
                        }
                    }
                }
            )
            
            # Update user statistics (if it was pending, decrement it)
            if complaint['status'] == 'Pending':
                users_collection.update_one(
                    {'email': complaint['user_email']},
                    {'$inc': {'pending_complaints': -1}}
                )
            
            # Create notification for user
            notification = {
                'user_email': complaint['user_email'],
                'complaint_id': complaint_id,
                'message': f'Your complaint #{complaint_id} has been marked as a Fake Report. Reason: {reason}',
                'type': 'status_update',
                'created_at': datetime.now(),
                'read': False
            }
            notifications_collection.insert_one(notification)
            
            # Send Email Notification
            try:
                msg = Message(f"Update on Complaint: #{complaint_id}",
                              recipients=[complaint['user_email']])
                msg.body = f"Hello,\n\nYour civic issue (Complaint ID: {complaint_id}) has been reviewed and marked as a Fake Report.\n\nReason: {reason}\n\nThank you for using our service."
                threading.Thread(target=send_async_email, args=(app, msg)).start()
            except Exception as e:
                print(f"Failed to send fake report email: {e}")
            
            return jsonify({'success': True})
        return jsonify({'success': False, 'message': 'Complaint not found'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/admin/all-complaints')
def admin_all_complaints():
    if 'user_email' not in session or session.get('user_role') != 'admin':
        return redirect(url_for('login'))

    status = request.args.get('status', 'all')
    category = request.args.get('category', 'all')

    query = {}
    if status != 'all':
        query['status'] = status
    if category != 'all':
        query['category'] = category

    complaints = list(complaints_collection.find(query).sort('created_at', -1))
    return render_template('admin_all_complaints.html',
                           complaints=complaints,
                           current_status=status,
                           current_category=category)

@app.route('/admin/edit-complaint/<complaint_id>', methods=['POST'])
def admin_edit_complaint(complaint_id):
    if 'user_email' not in session or session.get('user_role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    try:
        data = request.json
        category = data.get('category')
        title = data.get('title')
        location = data.get('location')
        
        complaint = complaints_collection.find_one({'complaint_id': complaint_id})
        
        if complaint:
            complaints_collection.update_one(
                {'complaint_id': complaint_id},
                {
                    '$set': {
                        'category': category,
                        'title': title,
                        'location': location,
                        'updated_at': datetime.now()
                    }
                }
            )
            return jsonify({'success': True})
        return jsonify({'success': False, 'message': 'Complaint not found'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/admin/delete-complaint/<complaint_id>', methods=['POST'])
def admin_delete_complaint(complaint_id):
    if 'user_email' not in session or session.get('user_role') != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    try:
        complaint = complaints_collection.find_one({'complaint_id': complaint_id})
        
        if complaint:
            # Update user stats
            status = complaint['status']
            if status == 'Pending':
                users_collection.update_one(
                    {'email': complaint['user_email']},
                    {'$inc': {'total_complaints': -1, 'pending_complaints': -1}}
                )
            elif status == 'Resolved':
                users_collection.update_one(
                    {'email': complaint['user_email']},
                    {'$inc': {'total_complaints': -1, 'resolved_complaints': -1}}
                )
            else:
                users_collection.update_one(
                    {'email': complaint['user_email']},
                    {'$inc': {'total_complaints': -1}}
                )
                
            complaints_collection.delete_one({'complaint_id': complaint_id})
            return jsonify({'success': True})
        return jsonify({'success': False, 'message': 'Complaint not found'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

if __name__ == '__main__':
    # Create admin user if not exists
    admin_exists = users_collection.find_one({'email': 'admin@civic.com'})
    if not admin_exists:
        admin_user = {
            'name': 'Admin',
            'email': 'admin@civic.com',
            'password': generate_password_hash('admin123'),
            'role': 'admin',
            'created_at': datetime.now()
        }
        users_collection.insert_one(admin_user)
        print("Admin user created - Email: admin@civic.com, Password: admin123")
    
    app.run(host='0.0.0.0', debug=True, port=5000)

