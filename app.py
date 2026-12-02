"""FoodieHub - Online Food Ordering (Flask + SQLite + Bootstrap)"""
import os, re, sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")
DATABASE_URL = os.environ.get("DATABASE_URL")   # Supabase/Postgres when set, else local SQLite
PG = bool(DATABASE_URL)
if PG:
    import psycopg2, psycopg2.extras
    IntegrityError = psycopg2.IntegrityError
else:
    IntegrityError = sqlite3.IntegrityError
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "foodiehub.db")
COUPONS = {"WELCOME10": 10, "SAVE20": 20}          # percent off
STATUSES = ["Placed", "Preparing", "Out for Delivery", "Delivered"]
CATEGORIES = [("Pizza", "🍕"), ("Burger", "🍔"), ("Indian", "🍛"), ("Chinese", "🥡"), ("Desserts", "🍰"), ("Drinks", "🥤")]

U = "https://images.unsplash.com/photo-%s?auto=format&fit=crop&w=700&q=75"
SEED = [  # name, category, price, description, emoji, unsplash id
 ("Margherita Pizza", "Pizza", 249, "Classic tomato, fresh mozzarella and basil on a wood-fired crust.", "🍕", "1574071318508-1cdbab80d002"),
 ("Farmhouse Pizza", "Pizza", 349, "Capsicum, onion, mushroom, tomato and sweet corn loaded with cheese.", "🍕", "1513104890138-7c749659a591"),
 ("Pepperoni Feast", "Pizza", 399, "Double pepperoni, mozzarella and a hint of chilli oil.", "🍕", "1628840042765-356cda07504e"),
 ("Classic Cheeseburger", "Burger", 179, "Juicy patty, melted cheddar, lettuce and house sauce in a toasted bun.", "🍔", "1568901346375-23c9450c58cd"),
 ("Crispy Veg Burger", "Burger", 139, "Golden veggie patty with tangy mayo and fresh crunch.", "🍔", "1571091718767-18b5b1457add"),
 ("Smoky BBQ Burger", "Burger", 229, "Grilled patty, caramelised onion and smoky BBQ glaze.", "🍔", "1550547660-d9450f859349"),
 ("Butter Chicken", "Indian", 329, "Tender chicken in a velvety tomato-butter gravy. Served with naan.", "🍛", "1603894584373-5ac82b2ae398"),
 ("Paneer Tikka Masala", "Indian", 289, "Charred paneer cubes simmered in a rich spiced masala.", "🍛", "1631452180519-c014fe946bc7"),
 ("Hyderabadi Biryani", "Indian", 299, "Fragrant basmati layered with spices, saffron and slow-cooked masala.", "🍚", "1563379091339-03b21ab4a4f8"),
 ("Masala Dosa", "Indian", 119, "Crisp rice crepe with spiced potato, sambar and coconut chutney.", "🥞", "1668236543090-82eba5ee5976"),
 ("Veg Hakka Noodles", "Chinese", 189, "Wok-tossed noodles with crunchy vegetables and soy.", "🍜", "1585032226651-759b368d7246"),
 ("Veg Manchurian", "Chinese", 199, "Crispy veg balls in a spicy garlic-soy sauce.", "🥡", "1625398407796-82650a8c135f"),
 ("Schezwan Fried Rice", "Chinese", 179, "Fiery schezwan sauce, wok-fried rice and spring onions.", "🍚", "1512058564366-18510be2db19"),
 ("Chocolate Lava Cake", "Desserts", 149, "Warm cake with a molten chocolate centre.", "🍰", "1624353365286-3f8d62daad51"),
 ("Gulab Jamun (2 pcs)", "Desserts", 79, "Soft milk dumplings soaked in cardamom syrup.", "🍡", "1666190092159-3171cf0fbb12"),
 ("Strawberry Cheesecake", "Desserts", 189, "Creamy baked cheesecake with strawberry compote.", "🍰", "1533134242443-d4fd215305ad"),
 ("Mango Lassi", "Drinks", 89, "Thick, chilled yoghurt drink with Alphonso mango.", "🥭", "1527661591475-527312dd65f5"),
 ("Cold Coffee", "Drinks", 119, "Iced coffee blended with milk and ice cream.", "☕", "1517701604599-bb29b565090c"),
 ("Fresh Lime Soda", "Drinks", 69, "Sweet-salty lime soda, super refreshing.", "🍹", "1544145945-f90425340c7e"),
]

class Conn:
    """Small wrapper so the same SQL (written with ?) runs on SQLite and Postgres."""
    def __init__(self):
        if PG:
            self.c = psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
        else:
            self.c = sqlite3.connect(DB); self.c.row_factory = sqlite3.Row
    def execute(self, sql, args=()):
        if PG:
            cur = self.c.cursor(); cur.execute(sql.replace("?", "%s"), args); return cur
        return self.c.execute(sql, args)
    def commit(self): self.c.commit()
    def rollback(self): self.c.rollback()
    def close(self): self.c.close()

def get_db():
    if "db" not in g: g.db = Conn()
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id @PK, name TEXT, email TEXT UNIQUE, phone TEXT, password TEXT, is_admin INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS categories(id @PK, name TEXT UNIQUE, emoji TEXT);
CREATE TABLE IF NOT EXISTS food_items(id @PK, name TEXT, category TEXT, price REAL, description TEXT, emoji TEXT, image TEXT, is_popular INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS cart(id @PK, user_id INTEGER, food_id INTEGER, quantity INTEGER DEFAULT 1, UNIQUE(user_id, food_id));
CREATE TABLE IF NOT EXISTS orders(id @PK, user_id INTEGER, subtotal REAL, discount REAL, delivery REAL, total REAL, coupon TEXT, address TEXT, phone TEXT, payment TEXT, status TEXT DEFAULT 'Placed', created TEXT DEFAULT @NOW);
CREATE TABLE IF NOT EXISTS order_items(id @PK, order_id INTEGER, food_id INTEGER, name TEXT, price REAL, quantity INTEGER);
CREATE TABLE IF NOT EXISTS reviews(id @PK, food_id INTEGER, user_id INTEGER, rating INTEGER, comment TEXT, created TEXT DEFAULT @NOW);
CREATE TABLE IF NOT EXISTS wishlist(user_id INTEGER, food_id INTEGER, UNIQUE(user_id, food_id));
CREATE TABLE IF NOT EXISTS messages(id @PK, name TEXT, email TEXT, message TEXT, created TEXT DEFAULT @NOW);
"""

def init_db():
    c = Conn()
    sch = SCHEMA.replace("@PK", "SERIAL PRIMARY KEY" if PG else "INTEGER PRIMARY KEY").replace("@NOW", "(CURRENT_TIMESTAMP::text)" if PG else "CURRENT_TIMESTAMP")
    for stmt in sch.split(";"):
        if stmt.strip(): c.execute(stmt)
    if not c.execute("SELECT 1 FROM food_items").fetchone():
        for n, e in CATEGORIES: c.execute("INSERT INTO categories(name,emoji) VALUES(?,?)", (n, e))
        for i, (n, cat, p, d, e, img) in enumerate(SEED):
            c.execute("INSERT INTO food_items(name,category,price,description,emoji,image,is_popular) VALUES(?,?,?,?,?,?,?)",
                      (n, cat, p, d, e, U % img, 1 if i in (0, 3, 6, 8, 10, 13, 16, 2) else 0))
    if not c.execute("SELECT 1 FROM users WHERE is_admin=1").fetchone():
        c.execute("INSERT INTO users(name,email,phone,password,is_admin) VALUES(?,?,?,?,1)",
                  ("Admin", "admin@foodiehub.com", "9999999999", generate_password_hash("admin123")))
    c.commit(); c.close()

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if "uid" not in session:
            flash("Please log in to continue.", "warning"); return redirect(url_for("login", next=request.path))
        return f(*a, **k)
    return w

def admin_required(f):
    @wraps(f)
    @login_required
    def w(*a, **k):
        if not session.get("admin"):
            flash("Admin access only.", "danger"); return redirect(url_for("home"))
        return f(*a, **k)
    return w

@app.context_processor
def inject():
    n, wl = 0, set()
    if "uid" in session:
        d = get_db()
        n = d.execute("SELECT COALESCE(SUM(quantity),0) AS n FROM cart WHERE user_id=?", (session["uid"],)).fetchone()["n"]
        wl = {r["food_id"] for r in d.execute("SELECT food_id FROM wishlist WHERE user_id=?", (session["uid"],))}
    return dict(cart_count=n, wishlist=wl, categories=CATEGORIES, statuses=STATUSES)

FOOD_Q = "SELECT f.*, ROUND(AVG(r.rating),1) AS rating, COUNT(r.id) AS reviews FROM food_items f LEFT JOIN reviews r ON r.food_id=f.id"

@app.route("/")
def home():
    d = get_db()
    popular = d.execute(FOOD_Q + " WHERE f.is_popular=1 GROUP BY f.id LIMIT 8").fetchall()
    return render_template("home.html", popular=popular)

@app.route("/menu")
def menu():
    q, cat = request.args.get("q", "").strip(), request.args.get("category", "")
    lo, hi, sort = request.args.get("min", ""), request.args.get("max", ""), request.args.get("sort", "")
    sql, args = FOOD_Q + " WHERE 1=1", []
    if q: sql += " AND (f.name LIKE ? OR f.description LIKE ?)"; args += [f"%{q}%"] * 2
    if cat: sql += " AND f.category=?"; args.append(cat)
    if lo.isdigit(): sql += " AND f.price>=?"; args.append(int(lo))
    if hi.isdigit(): sql += " AND f.price<=?"; args.append(int(hi))
    sql += " GROUP BY f.id" + {"low": " ORDER BY f.price", "high": " ORDER BY f.price DESC", "rating": " ORDER BY rating DESC"}.get(sort, " ORDER BY f.id")
    items = get_db().execute(sql, args).fetchall()
    return render_template("menu.html", items=items, q=q, cat=cat, lo=lo, hi=hi, sort=sort)

@app.route("/food/<int:fid>", methods=["GET", "POST"])
def food(fid):
    d = get_db()
    if request.method == "POST":
        if "uid" not in session: return redirect(url_for("login"))
        d.execute("INSERT INTO reviews(food_id,user_id,rating,comment) VALUES(?,?,?,?)",
                  (fid, session["uid"], int(request.form["rating"]), request.form["comment"].strip()))
        d.commit(); flash("Thanks for your review!", "success"); return redirect(url_for("food", fid=fid))
    item = d.execute(FOOD_Q + " WHERE f.id=? GROUP BY f.id", (fid,)).fetchone()
    if not item: return redirect(url_for("menu"))
    revs = d.execute("SELECT r.*, u.name FROM reviews r JOIN users u ON u.id=r.user_id WHERE food_id=? ORDER BY r.id DESC", (fid,)).fetchall()
    return render_template("food.html", f=item, revs=revs)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        try:
            get_db().execute("INSERT INTO users(name,email,phone,password) VALUES(?,?,?,?)",
                             (f["name"].strip(), f["email"].strip().lower(), f["phone"].strip(), generate_password_hash(f["password"])))
            get_db().commit(); flash("Account created! Log in — use code WELCOME10 on your first order.", "success")
            return redirect(url_for("login"))
        except IntegrityError:
            get_db().rollback(); flash("That email is already registered.", "danger")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = get_db().execute("SELECT * FROM users WHERE email=?", (request.form["email"].strip().lower(),)).fetchone()
        if u and check_password_hash(u["password"], request.form["password"]):
            session.update(uid=u["id"], name=u["name"], admin=bool(u["is_admin"]))
            return redirect(request.args.get("next") or url_for("admin" if u["is_admin"] else "home"))
        flash("Wrong email or password.", "danger")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("home"))

@app.route("/wishlist")
@login_required
def wishlist_page():
    items = get_db().execute(FOOD_Q + " JOIN wishlist w ON w.food_id=f.id WHERE w.user_id=? GROUP BY f.id", (session["uid"],)).fetchall()
    return render_template("menu.html", items=items, q="", cat="", lo="", hi="", sort="", title="My Wishlist")

@app.route("/wishlist/toggle/<int:fid>")
@login_required
def wishlist_toggle(fid):
    d = get_db()
    if d.execute("DELETE FROM wishlist WHERE user_id=? AND food_id=?", (session["uid"], fid)).rowcount == 0:
        d.execute("INSERT INTO wishlist VALUES(?,?)", (session["uid"], fid))
    d.commit(); return redirect(request.referrer or url_for("menu"))

@app.route("/cart")
@login_required
def cart():
    items, sub = cart_items()
    return render_template("cart.html", items=items, sub=sub, **totals(sub))

def cart_items():
    rows = get_db().execute("SELECT c.id cid, c.quantity, f.* FROM cart c JOIN food_items f ON f.id=c.food_id WHERE c.user_id=?", (session["uid"],)).fetchall()
    return rows, sum(r["price"] * r["quantity"] for r in rows)

def totals(sub):
    code = session.get("coupon")
    disc = round(sub * COUPONS.get(code, 0) / 100, 2)
    delivery = 0 if sub == 0 or sub >= 500 else 40
    return dict(disc=disc, delivery=delivery, total=sub - disc + delivery, code=code if disc else None)

@app.route("/cart/add/<int:fid>")
@login_required
def cart_add(fid):
    d = get_db()
    d.execute("INSERT INTO cart(user_id,food_id,quantity) VALUES(?,?,1) ON CONFLICT(user_id,food_id) DO UPDATE SET quantity=cart.quantity+1", (session["uid"], fid))
    d.commit(); flash("Added to cart 🛒", "success"); return redirect(request.referrer or url_for("menu"))

@app.route("/cart/update/<int:cid>/<op>")
@login_required
def cart_update(cid, op):
    d = get_db()
    if op == "inc": d.execute("UPDATE cart SET quantity=quantity+1 WHERE id=? AND user_id=?", (cid, session["uid"]))
    elif op == "dec":
        d.execute("UPDATE cart SET quantity=quantity-1 WHERE id=? AND user_id=?", (cid, session["uid"]))
        d.execute("DELETE FROM cart WHERE quantity<=0")
    else: d.execute("DELETE FROM cart WHERE id=? AND user_id=?", (cid, session["uid"]))
    d.commit(); return redirect(url_for("cart"))

@app.route("/coupon", methods=["POST"])
@login_required
def coupon():
    code = request.form["code"].strip().upper()
    if code in COUPONS: session["coupon"] = code; flash(f"{code} applied — {COUPONS[code]}% off!", "success")
    else: session.pop("coupon", None); flash("Invalid coupon code.", "danger")
    return redirect(request.referrer or url_for("cart"))

@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items, sub = cart_items()
    if not items: return redirect(url_for("cart"))
    t = totals(sub)
    if request.method == "POST":
        f, d = request.form, get_db()
        cur = d.execute("INSERT INTO orders(user_id,subtotal,discount,delivery,total,coupon,address,phone,payment) VALUES(?,?,?,?,?,?,?,?,?) RETURNING id",
            (session["uid"], sub, t["disc"], t["delivery"], t["total"], t["code"], f"{f['address']}, {f['city']} - {f['pincode']}", f["phone"], f["payment"]))
        oid = cur.fetchone()["id"]
        for r in items:
            d.execute("INSERT INTO order_items(order_id,food_id,name,price,quantity) VALUES(?,?,?,?,?)", (oid, r["id"], r["name"], r["price"], r["quantity"]))
        d.execute("DELETE FROM cart WHERE user_id=?", (session["uid"],)); d.commit(); session.pop("coupon", None)
        flash(f"Order #{oid} placed successfully! 🎉", "success"); return redirect(url_for("orders"))
    return render_template("checkout.html", items=items, sub=sub, **t)

@app.route("/orders")
@login_required
def orders():
    d = get_db()
    os_ = d.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (session["uid"],)).fetchall()
    data = [(o, d.execute("SELECT * FROM order_items WHERE order_id=?", (o["id"],)).fetchall()) for o in os_]
    return render_template("orders.html", data=data)

@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        f = request.form
        get_db().execute("INSERT INTO messages(name,email,message) VALUES(?,?,?)", (f["name"], f["email"], f["message"])); get_db().commit()
        flash("Thanks! We'll get back to you soon.", "success"); return redirect(url_for("contact"))
    return render_template("contact.html")

@app.route("/admin", methods=["GET", "POST"])
@admin_required
def admin():
    d = get_db()
    if request.method == "POST":
        f = request.form; a = f["action"]
        if a == "add":
            d.execute("INSERT INTO food_items(name,category,price,description,emoji,image,is_popular) VALUES(?,?,?,?,?,?,?)",
                      (f["name"], f["category"], float(f["price"]), f["description"], dict(CATEGORIES).get(f["category"], "🍽️"), f["image"], 1 if f.get("popular") else 0))
        elif a == "price": d.execute("UPDATE food_items SET price=? WHERE id=?", (float(f["price"]), f["id"]))
        elif a == "delete": d.execute("DELETE FROM food_items WHERE id=?", (f["id"],))
        elif a == "status": d.execute("UPDATE orders SET status=? WHERE id=?", (f["status"], f["id"]))
        d.commit(); flash("Saved.", "success"); return redirect(url_for("admin"))
    stats = d.execute("SELECT COUNT(*) n, COALESCE(SUM(total),0) rev FROM orders").fetchone()
    return render_template("admin.html", foods=d.execute("SELECT * FROM food_items ORDER BY id DESC").fetchall(),
        orders=d.execute("SELECT o.*, u.name uname FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.id DESC").fetchall(),
        users=d.execute("SELECT * FROM users WHERE is_admin=0").fetchall(),
        msgs=d.execute("SELECT * FROM messages ORDER BY id DESC LIMIT 20").fetchall(), stats=stats)

init_db()
if __name__ == "__main__":
    app.run()
