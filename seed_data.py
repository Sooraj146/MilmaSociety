import random
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from config import get_db

def seed_db():
    db = get_db()
    
    # 1. Clear existing data
    db.users.delete_many({})
    db.farmers.delete_many({})
    db.rate_config.delete_many({})
    
    print("Database cleared.")

    # 2. Create Admin User
    admin_user = {
        "username": "admin",
        "password": generate_password_hash("admin123"),
        "name": "Society Admin",
        "role": "admin",
        "phone": "9876543210"
    }
    db.users.insert_one(admin_user)
    print("Admin user created.")

    # 3. Create Rate Configuration
    rate_config = {
        "effective_from": datetime.now() - timedelta(days=90),
        "slabs": [
            { "min_fat": 0.0, "max_fat": 2.9, "grade": "D", "rate_per_liter": 25.00 },
            { "min_fat": 3.0, "max_fat": 3.4, "grade": "C", "rate_per_liter": 30.00 },
            { "min_fat": 3.5, "max_fat": 3.9, "grade": "B", "rate_per_liter": 34.00 },
            { "min_fat": 4.0, "max_fat": 4.4, "grade": "A", "rate_per_liter": 38.00 },
            { "min_fat": 4.5, "max_fat": 10.0, "grade": "A+", "rate_per_liter": 42.00 }
        ],
        "is_current": True
    }
    db.rate_config.insert_one(rate_config)
    print("Rate configuration created.")

    # 4. Create Farmers
    kerala_names = [
        "Rajan Krishnan", "Sreejith Kumar", "Anitha Devi", "Binu Pappachan", 
        "Lekshmi Nair", "Prasannakumar V", "Sajeev Thomas", "Meera Rajesh", 
        "Vinod Bhaskar", "Mini Soman", "Gopalakrishnan P", "Sindhu Murali",
        "Jayan K", "Sobhana V", "Ramesh Babu"
    ]
    villages = ["Perumbavoor", "Kunnathunad", "Aluva", "Angamaly", "Muvattupuzha"]
    
    farmers = []
    for i, name in enumerate(kerala_names):
        farmer_id = f"F{i+1:03d}"
        village = random.choice(villages)
        
        farmer = {
            "farmer_id": farmer_id,
            "name": name,
            "phone": f"9{random.randint(100000000, 999999999)}",
            "address": {
                "house_name": f"{name.split()[0]} Villa",
                "village": village,
                "district": "Ernakulam",
                "state": "Kerala",
                "pincode": f"683{random.randint(100, 999)}"
            },
            "bank_details": {
                "account_number": f"{random.randint(1000000000, 9999999999)}",
                "ifsc_code": "SBI0001234",
                "bank_name": "State Bank of India",
                "branch": village
            },
            "join_date": datetime.now() - timedelta(days=random.randint(100, 500)),
            "is_active": True,
            "photo_url": "/static/photos/default.png",
            "collections": []
        }
        farmers.append(farmer)

    # 5. Add 60 days of collection data for each farmer
    print("Generating 60 days of collection data... This might take a moment.")
    start_date = datetime.now() - timedelta(days=60)
    
    for farmer in farmers:
        for day in range(61):
            current_date = (start_date + timedelta(days=day)).replace(hour=0, minute=0, second=0, microsecond=0)
            
            # 80% attendance
            if random.random() > 0.2:
                # Morning Shift
                qty = round(random.uniform(2.0, 12.0), 1)
                fat = round(random.uniform(2.5, 5.5), 1)
                snf = round(random.uniform(7.5, 9.5), 1)
                
                # Determine rate based on fat
                rate = 25.0
                grade = "D"
                for slab in rate_config['slabs']:
                    if slab['min_fat'] <= fat <= slab['max_fat']:
                        grade = slab['grade']
                        rate = slab['rate_per_liter']
                        break
                
                farmer['collections'].append({
                    "collection_id": f"C{current_date.strftime('%Y%m%d')}M{farmer['farmer_id']}",
                    "date": current_date,
                    "shift": "morning",
                    "quantity_liters": qty,
                    "fat_content": fat,
                    "snf": snf,
                    "quality_grade": grade,
                    "rate_per_liter": rate,
                    "amount": round(qty * rate, 2),
                    "recorded_at": current_date + timedelta(hours=6, minutes=random.randint(0, 120))
                })

                # Evening Shift (sometimes skip evening)
                if random.random() > 0.1:
                    qty = round(random.uniform(2.0, 10.0), 1)
                    fat = round(random.uniform(2.5, 5.2), 1)
                    snf = round(random.uniform(7.5, 9.3), 1)
                    
                    rate = 25.0
                    grade = "D"
                    for slab in rate_config['slabs']:
                        if slab['min_fat'] <= fat <= slab['max_fat']:
                            grade = slab['grade']
                            rate = slab['rate_per_liter']
                            break

                    farmer['collections'].append({
                        "collection_id": f"C{current_date.strftime('%Y%m%d')}E{farmer['farmer_id']}",
                        "date": current_date,
                        "shift": "evening",
                        "quantity_liters": qty,
                        "fat_content": fat,
                        "snf": snf,
                        "quality_grade": grade,
                        "rate_per_liter": rate,
                        "amount": round(qty * rate, 2),
                        "recorded_at": current_date + timedelta(hours=17, minutes=random.randint(0, 120))
                    })

    db.farmers.insert_many(farmers)
    print(f"Successfully seeded {len(farmers)} farmers with 60 days of data.")

if __name__ == "__main__":
    seed_db()
