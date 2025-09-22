from flask import Flask, render_template, request, redirect, session, flash, url_for, make_response, jsonify
import mysql.connector
import smtplib
from email.mime.text import MIMEText
import csv
from io import StringIO
import requests
import os
import json

app = Flask(__name__)
app.secret_key = 'super_secret_key'

# Admin credentials & email configuration
ADMIN_USERNAME = 'nishu'
ADMIN_PASSWORD = '1234'
ADMIN_EMAIL = 'nishwalnishu0@gmail.com'
APP_PASSWORD = 'iqrd kejb sxhj fqog'  # Gmail App Password

# Gemini API Config
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "AIzaSyCK96_r3vZne0iNsTO_ZQGG6v9ijV4UYIc")
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"

# Database connection
def get_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='nish@2002',
        database='churn_db'
    )

# Error handler
@app.errorhandler(405)
def method_not_allowed(e):
    return render_template('405.html'), 405

@app.route('/')
def index():
    return render_template('index.html')

# --- Feedback & Survey ---
@app.route('/submit_feedback', methods=['GET', 'POST'])
def submit_feedback():
    if not session.get('customer_logged_in'):
        return redirect(url_for('customer_login'))
    if request.method == 'POST':
        rating = int(request.form['rating'])
        comments = request.form['comments']
        customer_id = session['customer']['customer_id']
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO feedback (customer_id, rating, comments, created_at) VALUES (%s, %s, %s, NOW())",
                (customer_id, rating, comments)
            )
            if rating <= 2:
                cursor.execute("UPDATE users SET churn_prediction=1 WHERE customer_id=%s", (customer_id,))
            conn.commit()
            conn.close()
            flash('Feedback submitted successfully!')
        except Exception as e:
            print("Error in submit_feedback:", e)
            flash('Failed to submit feedback.')
        return redirect(url_for('customer_dashboard'))
    return render_template('submit_feedback.html')

@app.route('/view_feedback')
def view_feedback():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT f.*, u.name FROM feedback f JOIN users u ON f.customer_id = u.customer_id
            ORDER BY f.created_at DESC
        """)
        feedbacks = cursor.fetchall()
        conn.close()
        return render_template('view_feedback.html', feedbacks=feedbacks)
    except Exception as e:
        print("Error in view_feedback:", e)
        return "Internal Server Error", 500

# --- Chatbot (Gemini-powered, ALL queries) ---
@app.route('/chatbot', methods=['POST'])
def chatbot():
    if not session.get('customer_logged_in'):
        return jsonify({"response": "Please login first."})

    message = request.json.get("message", "")
    payload = {"contents": [{"parts": [{"text": message}]}]}
    headers = {"Content-Type": "application/json"}

    try:
        response = requests.post(GEMINI_API_URL, json=payload, headers=headers, timeout=15)
        if response.status_code == 200:
            result = response.json()
            # Access Gemini API response
            text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
            return jsonify({"response": text})
        else:
            print("Gemini API status:", response.status_code)
            return jsonify({"response": "Failed to get answer from Gemini."})
    except Exception as e:
        print("Gemini API error:", e)
        return jsonify({"response": "Error communicating with Gemini."})

# --- Gemini Chatbot (Churn Prediction) ---
@app.route('/gemini_chatbot', methods=['POST'])
def gemini_chatbot():
    if not session.get('customer_logged_in'):
        return jsonify({"response": "Please login to use the churn prediction tool."})

    data = request.json
    customer_data = data.get('customer_data', "")
    prompt_text = f"""
You are a churn prediction assistant.
The customer says: "{customer_data}"
Classify the message into churn_risk and reason.
You must ALWAYS reply ONLY in strict JSON, no explanations, no text outside JSON.
JSON format must be exactly like this:
{{
"churn_risk": "high" | "medium" | "low",
"reason": "general" | "complaint" | "inactivity" | "return" | "pricing" | "competitor" | "loyalty" | "leaving" | "offers"
}}
### Examples:
User: "hi"
Output: {{"churn_risk": "low", "reason": "general"}}
User: "I am unhappy with your service"
Output: {{"churn_risk": "high", "reason": "complaint"}}
User: "I don’t shop much these days"
Output: {{"churn_risk": "medium", "reason": "inactivity"}}
User: "I want to return a product"
Output: {{"churn_risk": "high", "reason": "return"}}
User: "too expensive, price high"
Output: {{"churn_risk": "medium", "reason": "pricing"}}
User: "I might switch to another company"
Output: {{"churn_risk": "high", "reason": "competitor"}}
User: "I love this service"
Output: {{"churn_risk": "low", "reason": "loyalty"}}
User: "I might leave soon"
Output: {{"churn_risk": "high", "reason": "leaving"}}
User: "Any offers available?"
Output: {{"churn_risk": "low", "reason": "offers"}}
Now classify the new customer message.
Output:
"""
    payload = {
        "contents": [{"parts": [{"text": prompt_text}]}]
    }
    headers = {
        'Content-Type': 'application/json'
    }
    try:
        response = requests.post(GEMINI_API_URL, json=payload, headers=headers, timeout=15)
        print("Gemini API response status:", response.status_code)
        print("Gemini API response body:", response.text)
        if response.status_code == 200:
            result = response.json()
            text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
            try:
                parsed = json.loads(text)
                churn_risk = parsed.get("churn_risk", "").lower()
                reason = parsed.get("reason", "").lower()
            except Exception as e:
                print("Gemini JSON parse error:", e, "Raw text:", text)
                return jsonify({"response": "Failed to parse Gemini response."})

            RESPONSE_MAP = {
                ("low", "general"): "You're a loyal customer! Thank you for staying with us.",
                ("high", "complaint"): "Based on our analysis, you are at high risk of churn. Consider exploring our new offers!",
                ("medium", "inactivity"): "Your churn risk is medium. Keep engaging with our platform!",
                ("high", "return"): "We’ve noted your request. Customers with frequent returns may be at higher churn risk. Please explore our new offers before making a decision!",
                ("medium", "pricing"): "We value your feedback. You might be at medium churn risk. Please check our latest offers and discounts designed just for you!",
                ("high", "competitor"): "This indicates a high churn risk. We’d love to retain you — check out our exclusive loyalty offers!",
                ("low", "loyalty"): "You're a loyal customer! Thank you for staying with us.",
                ("high", "leaving"): "You are at high risk of churn. Please give us a chance to improve — we have special offers waiting for you!",
                ("low", "offers"): "Check the Offers section in your dashboard for exclusive deals. Staying active helps you unlock more rewards!"
            }
            reply = RESPONSE_MAP.get(
                (churn_risk, reason),
                "Sorry, I couldn’t determine your churn risk. Please try again."
            )
            return jsonify({
                "response": reply,
                "churn_risk": churn_risk,
                "reason": reason
            })
        else:
            print("Error: Gemini API returned status", response.status_code)
            return jsonify({"response": "Failed to get prediction from Gemini."})
    except requests.exceptions.RequestException as e:
        print("Gemini API request exception:", e)
        return jsonify({"response": "Error communicating with Gemini."})

# --- Admin & User Authentication ---
@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['admin_username']
        password = request.form['admin_password']
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            session['admin_email'] = ADMIN_EMAIL
            session['app_password'] = APP_PASSWORD
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid admin credentials')
    return render_template('admin_login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/admin_logout')
def admin_logout():
    session.clear()
    return redirect(url_for('admin_login'))

# --- Admin Dashboard ---
@app.route('/admin_dashboard')
def admin_dashboard():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) AS total FROM users")
        total_customers = cursor.fetchone().get('total', 0)
        cursor.execute("SELECT COUNT(*) AS churned FROM users WHERE churn_prediction=1")
        churn_count = cursor.fetchone().get('churned', 0)
        cursor.execute("SELECT COUNT(*) AS total_offers FROM offers")
        total_offers = cursor.fetchone().get('total_offers', 0)
        cursor.execute("SELECT AVG(spend) AS avg FROM users WHERE churn_prediction=1")
        churned_avg_spend = cursor.fetchone().get('avg') or 0
        cursor.execute("SELECT AVG(spend) AS avg FROM users WHERE churn_prediction=0")
        non_churned_avg_spend = cursor.fetchone().get('avg') or 0
        cursor.execute("SELECT AVG(visits) AS avg FROM users WHERE churn_prediction=1")
        churned_avg_visits = cursor.fetchone().get('avg') or 0
        cursor.execute("SELECT AVG(visits) AS avg FROM users WHERE churn_prediction=0")
        non_churned_avg_visits = cursor.fetchone().get('avg') or 0
        cursor.execute("SELECT churn_prediction, COUNT(*) AS count FROM users GROUP BY churn_prediction")
        churn_data = cursor.fetchall()
        conn.close()
        churned_count = 0
        non_churned_count = 0
        for row in churn_data:
            if row['churn_prediction'] == 1:
                churned_count = row['count']
            else:
                non_churned_count = row['count']
        return render_template(
            'admin_dashboard.html',
            total_customers=total_customers,
            churn_count=churn_count,
            total_offers=total_offers,
            avg_spend_churned=round(churned_avg_spend, 2),
            avg_spend_nonchurned=round(non_churned_avg_spend, 2),
            avg_visits_churned=round(churned_avg_visits, 2),
            avg_visits_nonchurned=round(non_churned_avg_visits, 2),
            churned_count=churned_count,
            non_churned_count=non_churned_count
        )
    except Exception as e:
        print("Error in admin_dashboard:", e)
        return "Internal Server Error", 500

# --- Admin Settings ---
@app.route('/admin_settings', methods=['GET', 'POST'])
def admin_settings():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    return render_template('admin_settings.html')

# --- View Users ---
@app.route('/view_users')
def view_users():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.*, o.title AS offer_title
            FROM users u LEFT JOIN offers o ON u.offer_id = o.id
        """)
        users = cursor.fetchall()
        conn.close()
        return render_template('view_users.html', users=users)
    except Exception as e:
        print("Error in view_users:", e)
        return "Internal Server Error", 500

# --- Search User ---
@app.route('/search_user')
def search_user():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    query = request.args.get('query', '')
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.*, o.title AS offer_title
            FROM users u LEFT JOIN offers o ON u.offer_id = o.id
            WHERE u.customer_id LIKE %s
        """, ('%' + query + '%',))
        results = cursor.fetchall()
        conn.close()
        return render_template('view_users.html', users=results)
    except Exception as e:
        print("Error in search_user:", e)
        return "Internal Server Error", 500

# --- Add Customer ---
@app.route('/add_customer', methods=['GET', 'POST'])
def add_customer():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    if request.method == 'POST':
        try:
            name = request.form['name']
            age = request.form['age']
            visits = request.form['visits']
            spend = request.form['spend']
            email = request.form['email']
            password = request.form['password']
            churn = 1 if (int(visits) >= 5 and float(spend) <= 250) else 0
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT MAX(id) FROM users")
            last_id_row = cursor.fetchone()
            last_id = last_id_row[0] if last_id_row and last_id_row[0] is not None else 0
            customer_id = f"EC{1000 + last_id + 1}"
            cursor.execute("""
                INSERT INTO users (customer_id, name, age, visits, spend, churn_prediction, email, password)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (customer_id, name, age, visits, spend, churn, email, password))
            conn.commit()
            conn.close()
            flash('Customer added successfully!')
            return redirect(url_for('view_users'))
        except Exception as e:
            print("Error in add_customer:", e)
            flash('Failed to add customer.')
    return render_template('admin_add_users.html')

# --- Edit User ---
@app.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
def edit_user(user_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        if request.method == 'POST':
            name = request.form['name']
            email = request.form['email']
            visits = request.form['visits']
            spend = request.form['spend']
            cursor.execute("""
                UPDATE users SET name=%s, email=%s, visits=%s, spend=%s WHERE id=%s
            """, (name, email, visits, spend, user_id))
            conn.commit()
            conn.close()
            flash('User updated successfully!')
            return redirect(url_for('view_users'))
        cursor.execute("SELECT * FROM users WHERE id=%s", (user_id,))
        user = cursor.fetchone()
        conn.close()
        return render_template('edit_user.html', user=user)
    except Exception as e:
        print("Error in edit_user:", e)
        return "Internal Server Error", 500

# --- Delete User ---
@app.route('/delete_user/<int:user_id>', methods=['GET', 'POST'])
def delete_user(user_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    if request.method == 'POST':
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM users WHERE id=%s", (user_id,))
            conn.commit()
            conn.close()
            flash('Customer deleted successfully.')
        except Exception as e:
            print("Error in delete_user:", e)
            flash('Failed to delete customer.')
        return redirect(url_for('view_users'))
    else:
        return render_template('confirm_delete.html', user_id=user_id)

# --- Export Users ---
@app.route('/export_users')
def export_users():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users")
        users = cursor.fetchall()
        conn.close()
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(['Customer ID', 'Name', 'Email', 'Age', 'Visits', 'Spend', 'Churn', 'Offer'])
        for user in users:
            writer.writerow([
                user['customer_id'], user['name'], user['email'], user['age'],
                user['visits'], user['spend'], user['churn_prediction'], user.get('offer_id', '')
            ])
        response = make_response(output.getvalue())
        response.headers['Content-Disposition'] = 'attachment; filename=users.csv'
        response.headers['Content-Type'] = 'text/csv'
        return response
    except Exception as e:
        print("Error in export_users:", e)
        return "Internal Server Error", 500

# --- View Offers ---
@app.route('/view_offers')
def view_offers():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM offers")
        offers = cursor.fetchall()
        conn.close()
        return render_template('all_offers.html', offers=offers)
    except Exception as e:
        print("Error in view_offers:", e)
        return "Internal Server Error", 500

# --- Insert Offer ---
@app.route('/insert_offer', methods=['POST'])
def insert_offer():
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'error': 'Unauthorized'})
    try:
        title = request.form.get('title')
        description = request.form.get('description')
        if not title or not description:
            return jsonify({'success': False, 'error': 'Missing fields'})
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO offers (title, description) VALUES (%s, %s)", (title, description))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    except Exception as e:
        print("Error in insert_offer:", e)
        return jsonify({'success': False, 'error': str(e)})

# --- Delete Offer ---
@app.route('/delete_offer/<int:offer_id>', methods=['POST'])
def delete_offer(offer_id):
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'error': 'Unauthorized'})
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM offers WHERE id=%s", (offer_id,))
        conn.commit()
        conn.close()
        return jsonify({'success': True})
    except Exception as e:
        print("Error in delete_offer:", e)
        return jsonify({'success': False, 'error': str(e)})

# --- Add Offer to Customer ---
@app.route('/add_offer', methods=['GET', 'POST'])
def add_offer():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM offers")
        offers = cursor.fetchall()
        cursor.execute("SELECT * FROM users WHERE churn_prediction=1")
        churn_users = cursor.fetchall()
        conn.close()
        if request.method == 'POST':
            offer_id = request.form.get('offer_id')
            customer_id = request.form.get('customer_id')
            if not offer_id or not customer_id:
                flash('Please select both offer and customer.')
                return redirect(url_for('add_offer'))
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET offer_id=%s WHERE customer_id=%s", (offer_id, customer_id))
            conn.commit()
            cursor.execute("SELECT email, name FROM users WHERE customer_id=%s", (customer_id,))
            user = cursor.fetchone()
            if user:
                # Ensure email is string; user[0] is email
                email_address = user[0]
                send_email(email_address, offer_id)
                flash(f"Offer sent and email dispatched to {user[1]}")
            conn.close()
            return redirect(url_for('add_offer'))
        return render_template('add_offer.html', offers=offers, churn_users=churn_users)
    except Exception as e:
        print("Error in add_offer:", e)
        return "Internal Server Error", 500

# --- Assign Offer to Customer ---
@app.route('/assign_offer', methods=['POST'])
def assign_offer():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    customer_id = request.form['customer_id']
    offer_id = request.form['offer_id']
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE customer_id=%s", (customer_id,))
        customer = cursor.fetchone()
        if customer:
            cursor.execute("UPDATE users SET offer_id=%s WHERE customer_id=%s", (offer_id, customer_id))
            conn.commit()
            cursor.execute("SELECT email, name FROM users WHERE customer_id=%s", (customer_id,))
            user = cursor.fetchone()
            if user:
                email_address = user[0]
                send_email(email_address, offer_id)
                flash(f"Offer #{offer_id} sent to {user[1]}")
        else:
            flash("Customer not found.")
        conn.close()
    except Exception as e:
        print("Error in assign_offer:", e)
        flash('Failed to assign offer.')
    return redirect(url_for('view_offers'))

# --- Customer Login / Register ---
@app.route('/customer_login', methods=['GET', 'POST'])
def customer_login():
    if request.method == 'POST':
        try:
            if 'customer_login' in request.form:
                customer_id = request.form['customer_id']
                password = request.form['customer_password']
                conn = get_connection()
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM users WHERE customer_id=%s AND password=%s", (customer_id, password))
                user = cursor.fetchone()
                conn.close()
                if user:
                    session['customer_logged_in'] = True
                    session['customer'] = user
                    return redirect(url_for('customer_dashboard'))
                else:
                    flash('Invalid credentials')
            elif 'customer_register' in request.form:
                name = request.form['name']
                age = request.form['age']
                visits = request.form['visits']
                spend = request.form['spend']
                email = request.form['email']
                password = request.form['password']
                churn = 1 if (int(visits) >= 5 and float(spend) <= 250) else 0
                conn = get_connection()
                cursor = conn.cursor()
                cursor.execute("SELECT MAX(id) FROM users")
                last_id_row = cursor.fetchone()
                last_id = last_id_row[0] if last_id_row and last_id_row[0] is not None else 0
                customer_id = f"EC{1000 + last_id + 1}"
                cursor.execute("""
                    INSERT INTO users (customer_id, name, age, visits, spend, churn_prediction, email, password)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (customer_id, name, age, visits, spend, churn, email, password))
                conn.commit()
                conn.close()
                flash(f"Registration successful! Your Customer ID is {customer_id}")
                return redirect(url_for('customer_login'))
        except:
            pass
    return render_template('customer_login.html')

# --- Customer Dashboard ---
@app.route('/customer_dashboard')
def customer_dashboard():
    if not session.get('customer_logged_in'):
        return redirect(url_for('customer_login'))
    try:
        customer = session.get('customer')
        customer_id = customer.get('customer_id')
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE customer_id=%s", (customer_id,))
        customer_data = cursor.fetchone()
        offer = None
        if customer_data and customer_data.get('offer_id'):
            cursor.execute("SELECT * FROM offers WHERE id=%s", (customer_data['offer_id'],))
            offer = cursor.fetchone()
        conn.close()
        return render_template('customer_dashboard.html', customer=customer_data, offer=offer)
    except Exception as e:
        print("Error in customer_dashboard:", e)
        return "Internal Server Error", 500

# --- Offers Management ---
@app.route('/offers_management')
def offers_management():
    if not session.get('customer_logged_in'):
        return redirect(url_for('customer_login'))
    try:
        customer = session.get('customer')
        customer_id = customer.get('customer_id')
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE customer_id=%s", (customer_id,))
        customer_data = cursor.fetchone()
        offer = None
        if customer_data and customer_data.get('offer_id'):
            cursor.execute("SELECT * FROM offers WHERE id=%s", (customer_data['offer_id'],))
            offer = cursor.fetchone()
        conn.close()
        return render_template('offers_management.html', customer=customer_data, offer=offer)
    except Exception as e:
        print("Error in offers_management:", e)
        return "Internal Server Error", 500

# --- Customer Settings ---
@app.route('/customer_settings', methods=['GET', 'POST'])
def customer_settings():
    if not session.get('customer_logged_in'):
        return redirect(url_for('customer_login'))
    if request.method == 'POST':
        try:
            new_password = request.form['new_password']
            confirm_password = request.form['confirm_password']
            if new_password != confirm_password:
                flash('Passwords do not match.')
                return redirect(url_for('customer_settings'))
            customer_id = session['customer']['customer_id']
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET password=%s WHERE customer_id=%s", (new_password, customer_id))
            conn.commit()
            conn.close()
            flash('Password updated successfully.')
        except Exception as e:
            print("Error in customer_settings:", e)
            flash('Failed to update password.')
    return render_template('customer_settings.html')

# --- Customer Logout ---
@app.route('/customer_logout')
def customer_logout():
    session.clear()
    return redirect(url_for('customer_login'))

# --- Email Function ---
def send_email(to_email, offer_id):
    # Ensure to_email is a string (fix for tuple issue)
    if isinstance(to_email, tuple):
        to_email = to_email[0]
    subject = "Special Offer Just for You!"
    body = f"""Dear Customer,
We noticed you might leave us. Here's a special offer just for you: Offer #{offer_id}
Thank you for being a valuable customer!
- Your Company
"""
    msg = MIMEText(body)
    msg['Subject'] = subject
    msg['From'] = session.get('admin_email', ADMIN_EMAIL)
    msg['To'] = to_email
    try:
        server = smtplib.SMTP_SSL('smtp.gmail.com', 465)
        server.login(session.get('admin_email', ADMIN_EMAIL), session.get('app_password', APP_PASSWORD))
        server.send_message(msg)
        server.quit()
    except Exception as e:
        print("Email send error:", e)

# --- Churn Prediction Placeholder ---
@app.route('/predict_churn', methods=['GET', 'POST'])
def predict_churn():
    customer = None
    searched = False
    if request.method == 'POST':
        customer_id = request.form['customer_id']
        try:
            conn = get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM users WHERE customer_id=%s", (customer_id,))
            customer = cursor.fetchone()
            conn.close()
            searched = True
        except:
            pass
    return render_template('predict_churn.html', customer=customer, searched=searched)

# --- Customer Registration ---
@app.route('/customer_register', methods=['GET', 'POST'])
def customer_register():
    if request.method == 'POST':
        try:
            name = request.form['name']
            age = request.form['age']
            visits = request.form['visits']
            spend = request.form['spend']
            email = request.form['email']
            password = request.form['password']
            churn = 1 if (int(visits) >= 5 and float(spend) <= 250) else 0
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT MAX(id) FROM users")
            last_id_row = cursor.fetchone()
            last_id = last_id_row[0] if last_id_row and last_id_row[0] is not None else 0
            customer_id = f"EC{1000 + last_id + 1}"
            cursor.execute("""
                INSERT INTO users (customer_id, name, age, visits, spend, churn_prediction, email, password)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (customer_id, name, age, visits, spend, churn, email, password))
            conn.commit()
            conn.close()
            flash(f"Registration successful! Your Customer ID is {customer_id}")
            return redirect(url_for('customer_login'))
        except:
            pass
    return render_template('customer_register.html')

# --- Voice Command ---
@app.route('/voice_command', methods=['POST'])
def voice_command():
    if not session.get('admin_logged_in'):
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 401
    data = request.get_json()
    command = data.get('command', '').lower()
    response = {}
    if "open churn prediction page" in command:
        response['action'] = 'redirect'
        response['url'] = url_for('predict_churn')
    elif "open users page" in command:
        response['action'] = 'redirect'
        response['url'] = url_for('view_users')
    elif "open offers page" in command:
        response['action'] = 'redirect'
        response['url'] = url_for('view_offers')
    elif "open admin settings" in command:
        response['action'] = 'redirect'
        response['url'] = url_for('admin_settings')
    elif "assign offer to all churn customers" in command:
        assign_offer_to_churn_customers()
        response['action'] = 'notify'
        response['message'] = 'Offers assigned to churn customers and emails sent.'
    elif "export all users" in command:
        response['action'] = 'export'
        response['message'] = 'Export triggered.'
    elif "logout admin" in command:
        session.clear()
        response['action'] = 'redirect'
        response['url'] = url_for('admin_login')
    else:
        response['action'] = 'unknown'
        response['message'] = 'Command not recognized.'
    return jsonify(response)

def assign_offer_to_churn_customers():
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id FROM offers ORDER BY RAND() LIMIT 1")
        offer = cursor.fetchone()
        if not offer:
            return
        offer_id = offer['id']
        cursor.execute("UPDATE users SET offer_id=%s WHERE churn_prediction=1", (offer_id,))
        conn.commit()
        cursor.execute("SELECT email, name FROM users WHERE churn_prediction=1")
        churn_customers = cursor.fetchall()
        for customer in churn_customers:
            email_address = customer[0]
            send_email(email_address, offer_id)
        conn.close()
    except Exception as e:
        print("Error assigning offer to churn customers:", e)

# --- Chatbot UI ---
@app.route('/chatbot_ui')
def chatbot_ui():
    if not session.get('customer_logged_in'):
        return redirect(url_for('customer_login'))
    return render_template('chatbot_ui.html')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)