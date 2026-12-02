# FoodieHub – Online Food Ordering Website
Flask + SQLite + Bootstrap 5.

## Run
    pip install -r requirements.txt
    python app.py
Open http://127.0.0.1:5000

The database (`foodiehub.db`) is created and seeded automatically on first run.

**Admin login:** admin@foodiehub.com / admin123 (change in app.py before deploying)
**Coupons:** WELCOME10 (10% off), SAVE20 (20% off). Free delivery above ₹500.

Food photos load from Unsplash (internet needed). If a photo can't load, an emoji tile appears instead.
Add your own photos by pasting any image URL in Admin → Food items.
