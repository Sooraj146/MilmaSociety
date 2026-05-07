import os
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, make_response
from werkzeug.security import generate_password_hash, check_password_hash
from bson.objectid import ObjectId
from xhtml2pdf import pisa
from io import BytesIO
import json

from config import get_db, Config

app = Flask(__name__)
app.secret_key = Config.SECRET_KEY

db = get_db()

# --- Middleware: Login Required ---
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please login to access this page.", "error")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- Helper Functions ---
def get_current_rate_config():
    return db.rate_config.find_one({"is_current": True})

def calculate_grade_and_rate(fat, snf):
    rate_config = get_current_rate_config()
    if not rate_config:
        return "N/A", 0.0
    
    for slab in rate_config['slabs']:
        if slab['min_fat'] <= fat <= slab['max_fat']:
            return slab['grade'], slab['rate_per_liter']
    return "D", 25.0 # Default fallback

# --- Authentication Routes ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = db.users.find_one({"username": username})
        
        if user and check_password_hash(user['password'], password):
            session['user_id'] = str(user['_id'])
            session['username'] = user['username']
            session['name'] = user['name']
            session['role'] = user['role']
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid username or password.", "error")
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for('login'))

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        username = request.form.get('username')
        phone = request.form.get('phone')
        new_password = request.form.get('new_password')
        
        user = db.users.find_one({"username": username, "phone": phone})
        
        if user:
            db.users.update_one(
                {"_id": user['_id']},
                {"$set": {"password": generate_password_hash(new_password)}}
            )
            flash("Password updated successfully. Please login.", "success")
            return redirect(url_for('login'))
        else:
            flash("Invalid username or phone number.", "error")
            
    return render_template('forgot_password.html')

# --- Dashboard Routes ---
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    from datetime import datetime
    now = datetime.now()
    return render_template('dashboard.html', now=now)

@app.route('/api/dashboard-stats')
@login_required
def dashboard_stats():
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + timedelta(days=1)
    yesterday = today - timedelta(days=1)
    
    # 1. Today's stats aggregation
    pipeline_today = [
        {"$unwind": "$collections"},
        {"$match": {
            "collections.date": {"$gte": today, "$lt": tomorrow}
        }},
        {"$group": {
            "_id": None,
            "total_liters": {"$sum": "$collections.quantity_liters"},
            "avg_fat": {"$avg": "$collections.fat_content"},
            "count": {"$sum": 1},
            "total_amount": {"$sum": "$collections.amount"}
        }}
    ]
    stats_today = list(db.farmers.aggregate(pipeline_today))
    stats_today = stats_today[0] if stats_today else {"total_liters": 0, "avg_fat": 0, "count": 0, "total_amount": 0}

    # 1b. Yesterday's liters for comparison
    pipeline_yesterday = [
        {"$unwind": "$collections"},
        {"$match": {
            "collections.date": {"$gte": yesterday, "$lt": today}
        }},
        {"$group": {
            "_id": None,
            "total_liters": {"$sum": "$collections.quantity_liters"}
        }}
    ]
    stats_yesterday = list(db.farmers.aggregate(pipeline_yesterday))
    yesterday_liters = stats_yesterday[0]['total_liters'] if stats_yesterday else 0

    # 1c. Total active farmers count
    active_farmers_count = db.farmers.count_documents({"is_active": True})

    # 2. Monthly total
    first_of_month = today.replace(day=1)
    pipeline_month = [
        {"$unwind": "$collections"},
        {"$match": {
            "collections.date": {"$gte": first_of_month, "$lt": tomorrow}
        }},
        {"$group": {
            "_id": None,
            "total_liters": {"$sum": "$collections.quantity_liters"},
            "total_amount": {"$sum": "$collections.amount"}
        }}
    ]
    stats_month = list(db.farmers.aggregate(pipeline_month))
    stats_month = stats_month[0] if stats_month else {"total_liters": 0, "total_amount": 0}

    # 2b. Last month's total for comparison
    last_month_end = first_of_month - timedelta(days=1)
    last_month_start = last_month_end.replace(day=1)
    pipeline_last_month = [
        {"$unwind": "$collections"},
        {"$match": {
            "collections.date": {"$gte": last_month_start, "$lte": last_month_end}
        }},
        {"$group": {
            "_id": None,
            "total_amount": {"$sum": "$collections.amount"}
        }}
    ]
    stats_last_month = list(db.farmers.aggregate(pipeline_last_month))
    last_month_amount = stats_last_month[0]['total_amount'] if stats_last_month else 0

    # 3. Daily trend (last 30 days)
    thirty_days_ago = today - timedelta(days=30)
    pipeline_trend = [
        {"$unwind": "$collections"},
        {"$match": {
            "collections.date": {"$gte": thirty_days_ago, "$lt": tomorrow}
        }},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$collections.date"}},
            "total_liters": {"$sum": "$collections.quantity_liters"}
        }},
        {"$sort": {"_id": 1}}
    ]
    trend_data = list(db.farmers.aggregate(pipeline_trend))

    return jsonify({
        "today": stats_today,
        "yesterday_liters": yesterday_liters,
        "active_farmers_count": active_farmers_count,
        "month": stats_month,
        "last_month_amount": last_month_amount,
        "trend": trend_data
    })

# --- Farmer CRUD Routes ---
@app.route('/farmers')
@login_required
def farmer_list():
    search = request.args.get('search', '')
    status = request.args.get('status', 'all')
    
    query = {}
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"farmer_id": {"$regex": search, "$options": "i"}},
            {"address.village": {"$regex": search, "$options": "i"}}
        ]
    
    if status == 'active':
        query['is_active'] = True
    elif status == 'inactive':
        query['is_active'] = False
        
    farmers = list(db.farmers.find(query))
    return render_template('farmers/list.html', farmers=farmers, search=search, status=status)

@app.route('/farmers/create', methods=['GET', 'POST'])
@login_required
def farmer_create():
    if request.method == 'POST':
        # Generate new ID
        last_farmer = db.farmers.find_one(sort=[("farmer_id", -1)])
        if last_farmer:
            new_id = f"F{int(last_farmer['farmer_id'][1:]) + 1:03d}"
        else:
            new_id = "F001"
            
        farmer_data = {
            "farmer_id": new_id,
            "name": request.form.get('name'),
            "phone": request.form.get('phone'),
            "address": {
                "house_name": request.form.get('house_name'),
                "village": request.form.get('village'),
                "district": request.form.get('district'),
                "state": request.form.get('state'),
                "pincode": request.form.get('pincode')
            },
            "bank_details": {
                "account_number": request.form.get('account_number'),
                "ifsc_code": request.form.get('ifsc_code'),
                "bank_name": request.form.get('bank_name'),
                "branch": request.form.get('branch')
            },
            "join_date": datetime.now(),
            "is_active": True,
            "photo_url": "/static/photos/default.png",
            "collections": []
        }
        db.farmers.insert_one(farmer_data)
        flash("Farmer added successfully!", "success")
        return redirect(url_for('farmer_list'))
    return render_template('farmers/create.html')

@app.route('/farmers/<farmer_id>')
@login_required
def farmer_view(farmer_id):
    farmer = db.farmers.find_one({"farmer_id": farmer_id})
    if not farmer:
        flash("Farmer not found.", "error")
        return redirect(url_for('farmer_list'))
    
    # Sort collections by date desc
    farmer['collections'] = sorted(farmer['collections'], key=lambda x: x['recorded_at'], reverse=True)
    return render_template('farmers/view.html', farmer=farmer)

@app.route('/farmers/<farmer_id>/edit', methods=['GET', 'POST'])
@login_required
def farmer_edit(farmer_id):
    farmer = db.farmers.find_one({"farmer_id": farmer_id})
    if request.method == 'POST':
        update_data = {
            "name": request.form.get('name'),
            "phone": request.form.get('phone'),
            "address": {
                "house_name": request.form.get('house_name'),
                "village": request.form.get('village'),
                "district": request.form.get('district'),
                "state": request.form.get('state'),
                "pincode": request.form.get('pincode')
            },
            "bank_details": {
                "account_number": request.form.get('account_number'),
                "ifsc_code": request.form.get('ifsc_code'),
                "bank_name": request.form.get('bank_name'),
                "branch": request.form.get('branch')
            }
        }
        db.farmers.update_one({"farmer_id": farmer_id}, {"$set": update_data})
        flash("Farmer updated successfully!", "success")
        return redirect(url_for('farmer_view', farmer_id=farmer_id))
    return render_template('farmers/edit.html', farmer=farmer)

@app.route('/farmers/<farmer_id>/delete', methods=['POST'])
@login_required
def farmer_delete(farmer_id):
    db.farmers.update_one({"farmer_id": farmer_id}, {"$set": {"is_active": False}})
    flash("Farmer deactivated successfully.", "success")
    return redirect(url_for('farmer_list'))

# --- Milk Collection Routes ---
@app.route('/collections/add', methods=['GET', 'POST'])
@login_required
def collection_add():
    farmers = list(db.farmers.find({"is_active": True}, {"farmer_id": 1, "name": 1}))
    if request.method == 'POST':
        farmer_id = request.form.get('farmer_id')
        date_str = request.form.get('date')
        shift = request.form.get('shift')
        qty = float(request.form.get('quantity'))
        fat = float(request.form.get('fat'))
        snf = float(request.form.get('snf'))
        
        date_obj = datetime.strptime(date_str, '%Y-%m-%d')
        grade, rate = calculate_grade_and_rate(fat, snf)
        
        # Check for duplicate
        existing = db.farmers.find_one({
            "farmer_id": farmer_id,
            "collections": {
                "$elemMatch": {"date": date_obj, "shift": shift}
            }
        })
        if existing:
            flash("Collection already recorded for this farmer on this date and shift.", "error")
            return redirect(url_for('collection_add'))

        new_collection = {
            "collection_id": f"C{date_obj.strftime('%Y%m%d')}{shift[0].upper()}{farmer_id}",
            "date": date_obj,
            "shift": shift,
            "quantity_liters": qty,
            "fat_content": fat,
            "snf": snf,
            "quality_grade": grade,
            "rate_per_liter": rate,
            "amount": round(qty * rate, 2),
            "recorded_at": datetime.now()
        }
        
        db.farmers.update_one({"farmer_id": farmer_id}, {"$push": {"collections": new_collection}})
        flash("Collection recorded successfully!", "success")
        return redirect(url_for('collection_today'))
        
    return render_template('collections/add.html', farmers=farmers, today=datetime.now().strftime('%Y-%m-%d'))

@app.route('/collections/bulk-add', methods=['GET', 'POST'])
@login_required
def collection_bulk_add():
    farmers = list(db.farmers.find({"is_active": True}, {"farmer_id": 1, "name": 1}))
    if request.method == 'POST':
        data = request.form.to_dict(flat=False)
        date_str = request.form.get('date')
        shift = request.form.get('shift')
        date_obj = datetime.strptime(date_str, '%Y-%m-%d')
        
        success_count = 0
        for i in range(len(data.get('farmer_id_row[]', []))):
            f_id = data['farmer_id_row[]'][i]
            if not f_id: continue
            
            qty = float(data['quantity_row[]'][i])
            fat = float(data['fat_row[]'][i])
            snf = float(data['snf_row[]'][i])
            
            grade, rate = calculate_grade_and_rate(fat, snf)
            
            new_collection = {
                "collection_id": f"C{date_obj.strftime('%Y%m%d')}{shift[0].upper()}{f_id}",
                "date": date_obj,
                "shift": shift,
                "quantity_liters": qty,
                "fat_content": fat,
                "snf": snf,
                "quality_grade": grade,
                "rate_per_liter": rate,
                "amount": round(qty * rate, 2),
                "recorded_at": datetime.now()
            }
            db.farmers.update_one({"farmer_id": f_id}, {"$push": {"collections": new_collection}})
            success_count += 1
            
        flash(f"Successfully recorded {success_count} entries.", "success")
        return redirect(url_for('collection_today'))
        
    return render_template('collections/bulk_add.html', farmers=farmers, today=datetime.now().strftime('%Y-%m-%d'))

@app.route('/collections/today')
@login_required
def collection_today():
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + timedelta(days=1)
    
    pipeline = [
        {"$unwind": "$collections"},
        {"$match": {
            "collections.date": {"$gte": today, "$lt": tomorrow}
        }},
        {"$project": {
            "name": 1,
            "farmer_id": 1,
            "collection": "$collections"
        }},
        {"$sort": {"collection.recorded_at": -1}}
    ]
    entries = list(db.farmers.aggregate(pipeline))
    
    stats = {
        "total_liters": sum(e['collection']['quantity_liters'] for e in entries),
        "morning_liters": sum(e['collection']['quantity_liters'] for e in entries if e['collection']['shift'] == 'morning'),
        "evening_liters": sum(e['collection']['quantity_liters'] for e in entries if e['collection']['shift'] == 'evening'),
        "farmer_count": len(set(e['farmer_id'] for e in entries))
    }
    
    return render_template('collections/today.html', entries=entries, stats=stats)

@app.route('/collections/history')
@login_required
def collection_history():
    start_date = request.args.get('start_date', (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d'))
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    
    start_obj = datetime.strptime(start_date, '%Y-%m-%d')
    end_obj = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
    
    pipeline = [
        {"$unwind": "$collections"},
        {"$match": {
            "collections.date": {"$gte": start_obj, "$lt": end_obj}
        }},
        {"$project": {
            "name": 1,
            "farmer_id": 1,
            "collection": "$collections"
        }},
        {"$sort": {"collection.date": -1, "collection.shift": -1}}
    ]
    entries = list(db.farmers.aggregate(pipeline))
    return render_template('collections/history.html', entries=entries, start_date=start_date, end_date=end_date)

# --- Report Routes ---

@app.route('/reports/payment-statement', methods=['GET', 'POST'])
@login_required
def report_payment_statement():
    from datetime import datetime, timedelta
    now = datetime.now()
    farmers = list(db.farmers.find({"is_active": True}, {"farmer_id": 1, "name": 1}))
    if request.method == 'POST':
        farmer_id = request.form.get('farmer_id')
        period = request.form.get('period') # e.g., "2024-01-01_2024-01-15"
        
        start_str, end_str = period.split('_')
        start_date = datetime.strptime(start_str, '%Y-%m-%d')
        end_date = datetime.strptime(end_str, '%Y-%m-%d')
        
        # Aggregation Pipeline for Payment Statement
        # 1. Match the specific farmer
        # 2. Unwind the collections array to process each entry
        # 3. Match collections within the date range
        # 4. Group to calculate summary stats
        pipeline = [
            {"$match": {"farmer_id": farmer_id}},
            {"$unwind": "$collections"},
            {"$match": {
                "collections.date": {"$gte": start_date, "$lte": end_date}
            }},
            {"$group": {
                "_id": "$farmer_id",
                "farmer_name": {"$first": "$name"},
                "bank_details": {"$first": "$bank_details"},
                "total_liters": {"$sum": "$collections.quantity_liters"},
                "avg_fat": {"$avg": "$collections.fat_content"},
                "total_amount": {"$sum": "$collections.amount"},
                "entries": {"$push": "$collections"}
            }}
        ]
        results = list(db.farmers.aggregate(pipeline))
        statement = results[0] if results else None
        
        return render_template('reports/payment_statement.html', 
                             statement=statement, 
                             farmers=farmers, 
                             period=period,
                             start_date=start_date,
                             end_date=end_date,
                             now=now,
                             timedelta=timedelta)
                             
    return render_template('reports/payment_statement.html', farmers=farmers, now=now, timedelta=timedelta)

@app.route('/reports/payment-statement/pdf/<farmer_id>/<period>')
@login_required
def report_payment_pdf(farmer_id, period):
    start_str, end_str = period.split('_')
    start_date = datetime.strptime(start_str, '%Y-%m-%d')
    end_date = datetime.strptime(end_str, '%Y-%m-%d')
    
    pipeline = [
        {"$match": {"farmer_id": farmer_id}},
        {"$unwind": "$collections"},
        {"$match": {"collections.date": {"$gte": start_date, "$lte": end_date}}},
        {"$group": {
            "_id": "$farmer_id",
            "farmer_name": {"$first": "$name"},
            "farmer_id": {"$first": "$farmer_id"},
            "address": {"$first": "$address"},
            "bank_details": {"$first": "$bank_details"},
            "total_liters": {"$sum": "$collections.quantity_liters"},
            "avg_fat": {"$avg": "$collections.fat_content"},
            "total_amount": {"$sum": "$collections.amount"},
            "entries": {"$push": "$collections"}
        }}
    ]
    results = list(db.farmers.aggregate(pipeline))
    if not results:
        return "No data found", 404
        
    statement = results[0]
    statement['entries'] = sorted(statement['entries'], key=lambda x: x['date'])
    
    html = render_template('components/payment_pdf.html', statement=statement, start_date=start_date, end_date=end_date)
    
    pdf = BytesIO()
    pisa.CreatePDF(BytesIO(html.encode("UTF-8")), dest=pdf)
    
    response = make_response(pdf.getvalue())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename=statement_{farmer_id}_{start_str}.pdf'
    return response

@app.route('/reports/daily', methods=['GET', 'POST'])
@login_required
def report_daily():
    date_str = request.form.get('date', datetime.now().strftime('%Y-%m-%d'))
    date_obj = datetime.strptime(date_str, '%Y-%m-%d')
    
    # Aggregation Pipeline for Daily Report
    # 1. Unwind collections
    # 2. Match entries for the selected date
    # 3. Group by shift to get shift-wise summary
    # 4. Also need a separate pipeline for grand total or handle it in Python
    pipeline = [
        {"$unwind": "$collections"},
        {"$match": {"collections.date": date_obj}},
        {"$group": {
            "_id": "$collections.shift",
            "total_liters": {"$sum": "$collections.quantity_liters"},
            "avg_fat": {"$avg": "$collections.fat_content"},
            "total_amount": {"$sum": "$collections.amount"},
            "farmer_count": {"$sum": 1}
        }}
    ]
    shift_stats = list(db.farmers.aggregate(pipeline))
    
    # Grand totals
    total_liters = sum(s['total_liters'] for s in shift_stats)
    total_amount = sum(s['total_amount'] for s in shift_stats)
    total_farmers = sum(s['farmer_count'] for s in shift_stats)
    avg_fat = sum(s['avg_fat'] * s['total_liters'] for s in shift_stats) / total_liters if total_liters > 0 else 0
    
    return render_template('reports/daily_report.html', 
                         shift_stats=shift_stats, 
                         date=date_str,
                         totals={
                             "liters": total_liters,
                             "amount": total_amount,
                             "farmers": total_farmers,
                             "avg_fat": avg_fat
                         })

@app.route('/reports/monthly', methods=['GET', 'POST'])
@login_required
def report_monthly():
    month_str = request.form.get('month', datetime.now().strftime('%Y-%m'))
    year, month = map(int, month_str.split('-'))
    
    start_date = datetime(year, month, 1)
    if month == 12:
        end_date = datetime(year + 1, 1, 1)
    else:
        end_date = datetime(year, month + 1, 1)
        
    # Aggregation Pipeline for Monthly Ranking
    # 1. Unwind collections
    # 2. Match entries within the month
    # 3. Group by farmer to get their totals
    # 4. Sort and limit to get top 10
    pipeline_top_qty = [
        {"$unwind": "$collections"},
        {"$match": {"collections.date": {"$gte": start_date, "$lt": end_date}}},
        {"$group": {
            "_id": "$farmer_id",
            "name": {"$first": "$name"},
            "total_liters": {"$sum": "$collections.quantity_liters"},
            "avg_fat": {"$avg": "$collections.fat_content"}
        }},
        {"$sort": {"total_liters": -1}},
        {"$limit": 10}
    ]
    top_farmers_qty = list(db.farmers.aggregate(pipeline_top_qty))
    
    pipeline_top_quality = [
        {"$unwind": "$collections"},
        {"$match": {"collections.date": {"$gte": start_date, "$lt": end_date}}},
        {"$group": {
            "_id": "$farmer_id",
            "name": {"$first": "$name"},
            "total_liters": {"$sum": "$collections.quantity_liters"},
            "avg_fat": {"$avg": "$collections.fat_content"}
        }},
        {"$sort": {"avg_fat": -1}},
        {"$limit": 10}
    ]
    top_farmers_quality = list(db.farmers.aggregate(pipeline_top_quality))
    
    # Monthly stats summary
    pipeline_summary = [
        {"$unwind": "$collections"},
        {"$match": {"collections.date": {"$gte": start_date, "$lt": end_date}}},
        {"$group": {
            "_id": None,
            "total_liters": {"$sum": "$collections.quantity_liters"},
            "total_amount": {"$sum": "$collections.amount"},
            "active_farmers": {"$addToSet": "$farmer_id"}
        }}
    ]
    summary_results = list(db.farmers.aggregate(pipeline_summary))
    summary = summary_results[0] if summary_results else {"total_liters": 0, "total_amount": 0, "active_farmers": []}
    summary['active_farmer_count'] = len(summary['active_farmers'])
    
    return render_template('reports/monthly_report.html', 
                         top_qty=top_farmers_qty, 
                         top_quality=top_farmers_quality,
                         summary=summary,
                         month=month_str)

@app.route('/reports/farmer/<farmer_id>')
@login_required
def report_farmer(farmer_id):
    farmer = db.farmers.find_one({"farmer_id": farmer_id})
    if not farmer:
        flash("Farmer not found", "error")
        return redirect(url_for('farmer_list'))
    
    # Aggregation for individual farmer report (last 6 months trend)
    six_months_ago = datetime.now() - timedelta(days=180)
    pipeline = [
        {"$match": {"farmer_id": farmer_id}},
        {"$unwind": "$collections"},
        {"$match": {"collections.date": {"$gte": six_months_ago}}},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m", "date": "$collections.date"}},
            "total_liters": {"$sum": "$collections.quantity_liters"},
            "avg_fat": {"$avg": "$collections.fat_content"},
            "total_amount": {"$sum": "$collections.amount"}
        }},
        {"$sort": {"_id": 1}}
    ]
    history = list(db.farmers.aggregate(pipeline))
    
    return render_template('reports/farmer_report.html', farmer=farmer, history=history)

# --- Settings Routes ---
@app.route('/settings/rates', methods=['GET', 'POST'])
@login_required
def settings_rates():
    if request.method == 'POST':
        min_fats = request.form.getlist('min_fat[]')
        max_fats = request.form.getlist('max_fat[]')
        grades = request.form.getlist('grade[]')
        rates = request.form.getlist('rate[]')
        
        slabs = []
        for i in range(len(min_fats)):
            slabs.append({
                "min_fat": float(min_fats[i]),
                "max_fat": float(max_fats[i]),
                "grade": grades[i],
                "rate_per_liter": float(rates[i])
            })
            
        # Update current rate config
        db.rate_config.update_many({}, {"$set": {"is_current": False}})
        db.rate_config.insert_one({
            "effective_from": datetime.now(),
            "slabs": slabs,
            "is_current": True
        })
        flash("Rate configuration updated!", "success")
        return redirect(url_for('settings_rates'))
        
    config = get_current_rate_config()
    history = list(db.rate_config.find({"is_current": False}).sort("effective_from", -1).limit(5))
    return render_template('settings/rate_config.html', config=config, history=history)

# --- Error Handlers ---
@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

if __name__ == '__main__':
    app.run(debug=True, port=5000)
