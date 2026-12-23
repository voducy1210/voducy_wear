import os
import uuid
from functools import wraps
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_wtf.csrf import CSRFProtect
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from sqlalchemy import func, or_

from forms import RegisterForm, LoginForm, CheckoutForm, ProductForm, CategoryForm
from models import db, User, Category, Product, Wishlist, Order, OrderItem, OrderHistory, seed_data

app = Flask(__name__)
app.config["SECRET_KEY"] = "voducy-wear-secret-2026"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///dy_fashion.db"
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

db.init_app(app)
csrf = CSRFProtect(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Vui lòng đăng nhập để sử dụng tính năng này!"
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Vui lòng đăng nhập bằng tài khoản Quản trị viên!", "warning")
            return redirect(url_for("login", next=request.url))
        if not current_user.is_admin:
            flash("Bạn không có quyền truy cập khu vực Quản trị!", "danger")
            return redirect(url_for("products_list"))
        return f(*args, **kwargs)
    return decorated


with app.app_context():
    db.create_all()
    seed_data()


@app.context_processor
def inject_globals():
    cart = session.get("cart", {}) if current_user.is_authenticated else {}
    cart_count = sum(cart.values())
    pending_orders_count = db.session.scalar(
        db.select(func.count(Order.id)).where(Order.status == "Chờ xác nhận")
    ) or 0

    wishlist_ids = set()
    if current_user.is_authenticated:
        wishlist_ids = set(
            db.session.execute(
                db.select(Wishlist.product_id).where(Wishlist.user_id == current_user.id)
            ).scalars().all()
        )

    return dict(
        cart_count=cart_count,
        pending_orders_count=pending_orders_count,
        wishlist_ids=wishlist_ids,
        wishlist_count=len(wishlist_ids),
        modal_login_form=LoginForm(formdata=None),
        modal_register_form=RegisterForm(formdata=None),
    )


def save_image_file(file_storage):
    ext = os.path.splitext(file_storage.filename)[1].lower()
    filename = f"{uuid.uuid4().hex}{ext}"
    file_storage.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
    return filename


def delete_image_file(filename):
    if filename:
        path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        if os.path.exists(path):
            os.remove(path)


def get_product_qty_in_cart(cart: dict, product_id: int) -> int:
    prefix = f"{product_id}:"
    return sum(qty for k, qty in cart.items() if k.startswith(prefix))


def query_catalog_products(default_sort="newest"):
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    sort = request.args.get("sort", default_sort)
    in_stock = request.args.get("in_stock", "")

    sold_subq = (
        db.select(
            OrderItem.product_id,
            func.coalesce(func.sum(OrderItem.quantity), 0).label("total_sold"),
        )
        .group_by(OrderItem.product_id)
        .subquery()
    )

    stmt = db.select(Product, func.coalesce(sold_subq.c.total_sold, 0).label("sold_qty")).outerjoin(
        sold_subq, Product.id == sold_subq.c.product_id
    )

    if q:
        stmt = stmt.where(
            or_(
                Product.name.ilike(f"%{q}%"),
                Product.brand.ilike(f"%{q}%"),
                Product.color.ilike(f"%{q}%"),
            )
        )
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if in_stock == "1":
        stmt = stmt.where(Product.stock > 0)

    if sort == "bestseller":
        stmt = stmt.order_by(func.coalesce(sold_subq.c.total_sold, 0).desc(), Product.stock.asc(), Product.id.desc())
    elif sort == "price_asc":
        stmt = stmt.order_by(Product.price.asc())
    elif sort == "price_desc":
        stmt = stmt.order_by(Product.price.desc())
    else:
        stmt = stmt.order_by(Product.id.desc())

    rows = db.session.execute(stmt).all()
    products = [row[0] for row in rows]
    sold_map = {row[0].id: int(row[1]) for row in rows}
    categories = db.session.execute(db.select(Category).order_by(Category.name)).scalars().all()

    return dict(
        products=products,
        sold_map=sold_map,
        categories=categories,
        q=q,
        selected_category_id=category_id,
        sort=sort,
        in_stock=in_stock,
    )


# =====================================================================
# XÁC THỰC TÀI KHOẢN (ĐĂNG KÝ / ĐĂNG NHẬP / ĐĂNG XUẤT)
# =====================================================================
@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("products_list"))

    next_url = request.args.get("next")
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(
            full_name=form.full_name.data.strip(),
            email=form.email.data.strip().lower(),
            phone=form.phone.data.strip(),
            address=form.address.data.strip(),
            role="customer",
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        flash(f"Chào mừng {user.full_name} đến với VODUCY WEAR®!", "success")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        return redirect(url_for("products_list"))

    if request.method == "POST" and next_url and next_url.startswith("/"):
        for field_errors in form.errors.values():
            for err in field_errors:
                flash(err, "danger")
        sep = "&" if "?" in next_url else "?"
        return redirect(f"{next_url}{sep}open_auth=register")

    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin_dashboard" if current_user.is_admin else "products_list"))

    next_url = request.args.get("next")
    form = LoginForm()
    if form.validate_on_submit():
        email_clean = form.email.data.strip().lower()
        user = db.session.scalar(db.select(User).where(User.email == email_clean))
        if user and user.check_password(form.password.data):
            login_user(user)
            flash(f"Đăng nhập thành công! Xin chào {user.full_name}.", "success")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect(url_for("admin_dashboard" if user.is_admin else "products_list"))

        flash("Email hoặc mật khẩu không chính xác!", "danger")
        if next_url and next_url.startswith("/"):
            sep = "&" if "?" in next_url else "?"
            return redirect(f"{next_url}{sep}open_auth=login")

    return render_template("login.html", form=form)


@app.get("/logout")
@login_required
def logout():
    logout_user()
    session.pop("cart", None)
    flash("Bạn đã đăng xuất khỏi hệ thống.", "info")
    return redirect(url_for("products_list"))


# =====================================================================
# CÁC TAB CHÍNH TRÊN THANH CÔNG CỤ (HOME / SẢN PHẨM MỚI / BÁN CHẠY / CHÍNH SÁCH)
# =====================================================================
@app.get("/")
def index():
    return redirect(url_for("products_list"))


@app.get("/products")
def products_list():
    ctx = query_catalog_products(default_sort="newest")
    return render_template("products.html", page_mode="home", **ctx)


@app.get("/new-arrivals")
def new_arrivals():
    ctx = query_catalog_products(default_sort="newest")
    return render_template("products.html", page_mode="new", **ctx)


@app.get("/bestsellers")
def bestsellers():
    ctx = query_catalog_products(default_sort="bestseller")
    return render_template("products.html", page_mode="bestseller", **ctx)


@app.get("/policies")
def policies():
    return render_template("policies.html")


@app.get("/about")
def about_page():
    return render_template("policy_detail.html", page_key="about")


@app.get("/shipping-policy")
def shipping_policy():
    return render_template("policy_detail.html", page_key="shipping")


@app.get("/return-policy")
def return_policy():
    return render_template("policy_detail.html", page_key="returns")


@app.get("/size-guide")
def size_guide():
    return render_template("policy_detail.html", page_key="size-guide")

@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        message = request.form.get("message", "").strip()

        if not full_name or not phone or not message:
            flash("Vui lòng điền đầy đủ Họ tên, Số điện thoại và Nội dung liên hệ!", "danger")
            return redirect(url_for("contact"))

        flash(f"Cảm ơn {full_name}! Yêu cầu của bạn đã được gửi tới VODUCY WEAR® Studio.", "success")
        return redirect(url_for("contact"))

    return render_template("contact.html")


@app.route("/products/<int:product_id>", methods=["GET", "POST"])
def product_detail(product_id):
    product = db.get_or_404(Product, product_id)
    cart = session.get("cart", {}) if current_user.is_authenticated else {}
    in_cart_total = get_product_qty_in_cart(cart, product.id)
    max_can_add = max(0, product.stock - in_cart_total)
    sizes = product.size_list()

    if request.method == "POST":
        if not current_user.is_authenticated:
            flash("Vui lòng đăng nhập để thêm sản phẩm vào giỏ hàng!", "warning")
            return redirect(url_for("product_detail", product_id=product.id, open_auth="login"))

        selected_size = request.form.get("size", sizes[0]).strip()
        if selected_size not in sizes:
            selected_size = sizes[0]

        try:
            qty = int(request.form.get("quantity", 1))
        except ValueError:
            qty = 0

        if qty < 1 or qty > max_can_add:
            flash(f"Số lượng không hợp lệ (chỉ có thể thêm tối đa {max_can_add} sản phẩm).", "danger")
            return redirect(url_for("product_detail", product_id=product.id))

        cart_key = f"{product.id}:{selected_size}"
        cart[cart_key] = cart.get(cart_key, 0) + qty
        session["cart"] = cart
        flash(f"✓ Đã thêm {qty} × {product.name} (Size {selected_size}) vào giỏ hàng.", "success")
        return redirect(url_for("product_detail", product_id=product.id))

    return render_template(
        "product_detail.html",
        product=product,
        sizes=sizes,
        in_cart_total=in_cart_total,
        max_can_add=max_can_add,
    )


# =====================================================================
# DANH SÁCH YÊU THÍCH (YÊU CẦU ĐĂNG NHẬP)
# =====================================================================
@app.get("/wishlist")
@login_required
def wishlist_view():
    entries = db.session.execute(
        db.select(Wishlist)
        .where(Wishlist.user_id == current_user.id)
        .order_by(Wishlist.id.desc())
    ).scalars().all()
    products = [w.product for w in entries if w.product]
    return render_template("wishlist.html", products=products)


@app.post("/wishlist/toggle/<int:product_id>")
def toggle_wishlist(product_id):
    product = db.get_or_404(Product, product_id)
    back_url = request.referrer or url_for("products_list")

    if not current_user.is_authenticated:
        flash("Vui lòng đăng nhập để lưu sản phẩm yêu thích!", "warning")
        sep = "&" if "?" in back_url else "?"
        return redirect(f"{back_url}{sep}open_auth=login")

    existing = db.session.scalar(
        db.select(Wishlist).where(
            Wishlist.user_id == current_user.id,
            Wishlist.product_id == product.id,
        )
    )
    if existing:
        db.session.delete(existing)
        db.session.commit()
        flash(f"Đã bỏ '{product.name}' khỏi danh sách yêu thích.", "info")
    else:
        db.session.add(Wishlist(user_id=current_user.id, product_id=product.id))
        db.session.commit()
        flash(f"♥ Đã thêm '{product.name}' vào danh sách yêu thích!", "success")

    return redirect(back_url)


# =====================================================================
# GIỎ HÀNG & THANH TOÁN (YÊU CẦU ĐĂNG NHẬP)
# =====================================================================
@app.post("/cart/add/<int:product_id>")
def add_to_cart(product_id):
    product = db.get_or_404(Product, product_id)
    back_url = request.referrer or url_for("products_list")

    if not current_user.is_authenticated:
        flash("Vui lòng đăng nhập để mua hàng!", "warning")
        sep = "&" if "?" in back_url else "?"
        return redirect(f"{back_url}{sep}open_auth=login")

    cart = session.get("cart", {})
    in_cart_total = get_product_qty_in_cart(cart, product.id)
    sizes = product.size_list()
    selected_size = request.form.get("size", sizes[0]).strip()
    if selected_size not in sizes:
        selected_size = sizes[0]

    if in_cart_total + 1 > product.stock:
        flash(f"Sản phẩm '{product.name}' đã hết hàng hoặc vượt quá tồn kho!", "danger")
    else:
        cart_key = f"{product.id}:{selected_size}"
        cart[cart_key] = cart.get(cart_key, 0) + 1
        session["cart"] = cart
        flash(f"✓ Đã thêm 1 × {product.name} (Size {selected_size}) vào giỏ hàng.", "success")

    return redirect(back_url)


@app.get("/cart")
@login_required
def cart_view():
    cart = session.get("cart", {})
    items = []
    total_amount = 0
    cleaned_cart = {}
    allocated_by_product = {}

    for cart_key, qty in cart.items():
        if ":" not in cart_key:
            continue
        prod_id_str, size = cart_key.split(":", 1)
        product = db.session.get(Product, int(prod_id_str))
        if product and product.stock > 0:
            already_used = allocated_by_product.get(product.id, 0)
            remaining_stock = max(0, product.stock - already_used)
            valid_qty = min(qty, remaining_stock)
            if valid_qty > 0:
                allocated_by_product[product.id] = already_used + valid_qty
                cleaned_cart[cart_key] = valid_qty
                subtotal = product.price * valid_qty
                total_amount += subtotal
                items.append({
                    "key": cart_key,
                    "product": product,
                    "size": size,
                    "quantity": valid_qty,
                    "subtotal": subtotal,
                })

    if cleaned_cart != cart:
        session["cart"] = cleaned_cart

    return render_template("cart.html", items=items, total_amount=total_amount)


@app.post("/cart/update")
@login_required
def update_cart():
    cart_key = request.form.get("key", "")
    action = request.form.get("action", "")
    cart = session.get("cart", {})

    if cart_key in cart and ":" in cart_key:
        prod_id = int(cart_key.split(":", 1)[0])
        product = db.get_or_404(Product, prod_id)
        if action == "inc":
            total_in_cart = get_product_qty_in_cart(cart, prod_id)
            if total_in_cart < product.stock:
                cart[cart_key] += 1
            else:
                flash(f"Đã đạt giới hạn tồn kho ({product.stock} sản phẩm).", "warning")
        elif action == "dec":
            cart[cart_key] -= 1
            if cart[cart_key] <= 0:
                del cart[cart_key]

    session["cart"] = cart
    return redirect(url_for("cart_view"))


@app.post("/cart/remove")
@login_required
def remove_from_cart():
    cart_key = request.form.get("key", "")
    cart = session.get("cart", {})
    cart.pop(cart_key, None)
    session["cart"] = cart
    flash("Đã xoá sản phẩm khỏi giỏ hàng.", "info")
    return redirect(url_for("cart_view"))


@app.post("/cart/clear")
@login_required
def clear_cart():
    session.pop("cart", None)
    flash("Đã xoá toàn bộ giỏ hàng.", "info")
    return redirect(url_for("cart_view"))


@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    cart = session.get("cart", {})
    if not cart:
        flash("Giỏ hàng đang trống, vui lòng chọn sản phẩm trước khi đặt hàng!", "warning")
        return redirect(url_for("cart_view"))

    items = []
    subtotal = 0
    for cart_key, qty in cart.items():
        if ":" not in cart_key:
            continue
        prod_id_str, size = cart_key.split(":", 1)
        product = db.session.get(Product, int(prod_id_str))
        if product:
            line_total = product.price * qty
            subtotal += line_total
            items.append({"product": product, "size": size, "quantity": qty, "subtotal": line_total})

    shipping_fee = 0 if subtotal >= 500000 else 30000
    grand_total = subtotal + shipping_fee

    form = CheckoutForm()
    if request.method == "GET":
        form.customer_name.data = current_user.full_name
        form.phone.data = current_user.phone
        form.email.data = current_user.email
        form.address.data = current_user.address

    if form.validate_on_submit():
        needed_by_prod = {}
        for item in items:
            pid = item["product"].id
            needed_by_prod[pid] = needed_by_prod.get(pid, 0) + item["quantity"]

        for pid, total_needed in needed_by_prod.items():
            product = db.session.get(Product, pid)
            if not product or product.stock < total_needed:
                avail = product.stock if product else 0
                name = product.name if product else "Sản phẩm"
                flash(f"'{name}' không đủ tồn kho (chỉ còn {avail} sản phẩm). Vui lòng điều chỉnh giỏ!", "danger")
                return redirect(url_for("cart_view"))

        order = Order(
            user_id=current_user.id,
            customer_name=form.customer_name.data.strip(),
            phone=form.phone.data.strip(),
            email=form.email.data.strip() if form.email.data else None,
            address=form.address.data.strip(),
            note=form.note.data.strip() if form.note.data else None,
            payment_method=form.payment_method.data,
            shipping_fee=shipping_fee,
            total_amount=grand_total,
            status="Chờ xác nhận",
        )
        db.session.add(order)
        db.session.flush()

        db.session.add(
            OrderHistory(
                order_id=order.id,
                status="Chờ xác nhận",
                label="Đặt hàng thành công",
                created_at=datetime.now(),
            )
        )

        for item in items:
            product = db.session.get(Product, item["product"].id)
            product.stock -= item["quantity"]
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    size=item["size"],
                    quantity=item["quantity"],
                    unit_price=product.price,
                )
            )

        db.session.commit()
        session.pop("cart", None)
        flash("Đặt hàng VODUCY WEAR® thành công!", "success")
        return redirect(url_for("order_success", order_id=order.id))

    return render_template(
        "checkout.html",
        form=form,
        items=items,
        subtotal=subtotal,
        shipping_fee=shipping_fee,
        grand_total=grand_total,
    )


@app.get("/orders/<int:order_id>")
@login_required
def order_success(order_id):
    order = db.get_or_404(Order, order_id)
    if order.user_id != current_user.id and not current_user.is_admin:
        flash("Bạn không có quyền xem đơn hàng này!", "danger")
        return redirect(url_for("products_list"))
    return render_template("order_success.html", order=order)


@app.get("/my-orders")
@login_required
def my_orders():
    orders = db.session.execute(
        db.select(Order).where(Order.user_id == current_user.id).order_by(Order.id.desc())
    ).scalars().all()
    return render_template("my_orders.html", orders=orders)


# =====================================================================
# PHÂN HỆ QUẢN TRỊ /admin (BẢO VỆ BỞI @admin_required)
# =====================================================================
@app.get("/admin")
@admin_required
def admin_dashboard():
    now = datetime.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    total_products = db.session.scalar(db.select(func.count(Product.id))) or 0
    pending_orders = db.session.scalar(
        db.select(func.count(Order.id)).where(Order.status == "Chờ xác nhận")
    ) or 0
    monthly_revenue = db.session.scalar(
        db.select(func.sum(Order.total_amount)).where(
            Order.status == "Hoàn tất",
            Order.created_at >= month_start,
        )
    ) or 0
    low_stock_count = db.session.scalar(
        db.select(func.count(Product.id)).where(Product.stock <= 5)
    ) or 0

    recent_orders = db.session.execute(
        db.select(Order).order_by(Order.id.desc()).limit(5)
    ).scalars().all()

    low_stock_products = db.session.execute(
        db.select(Product).where(Product.stock <= 5).order_by(Product.stock.asc())
    ).scalars().all()

    chart_data = []
    max_rev = 1
    for i in range(6, -1, -1):
        day = (now - timedelta(days=i)).date()
        d_start = datetime.combine(day, datetime.min.time())
        d_end = datetime.combine(day, datetime.max.time())
        rev = db.session.scalar(
            db.select(func.sum(Order.total_amount)).where(
                Order.status != "Đã huỷ",
                Order.created_at >= d_start,
                Order.created_at <= d_end,
            )
        ) or 0
        if rev > max_rev:
            max_rev = rev
        chart_data.append({"label": day.strftime("%d/%m"), "value": rev})

    return render_template(
        "admin/dashboard.html",
        current_month=now.month,
        total_products=total_products,
        pending_orders=pending_orders,
        monthly_revenue=monthly_revenue,
        low_stock_count=low_stock_count,
        recent_orders=recent_orders,
        low_stock_products=low_stock_products,
        chart_data=chart_data,
        max_rev=max_rev,
    )


@app.get("/admin/products")
@admin_required
def admin_products():
    page = request.args.get("page", 1, type=int)
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    stock_filter = request.args.get("stock", "")

    stmt = db.select(Product).order_by(Product.id.desc())
    if q:
        stmt = stmt.where(or_(Product.name.ilike(f"%{q}%"), Product.brand.ilike(f"%{q}%")))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if stock_filter == "in_stock":
        stmt = stmt.where(Product.stock > 0)
    elif stock_filter == "low_stock":
        stmt = stmt.where(Product.stock <= 5, Product.stock > 0)
    elif stock_filter == "out_of_stock":
        stmt = stmt.where(Product.stock == 0)

    pagination = db.paginate(stmt, page=page, per_page=6, error_out=False)
    categories = db.session.execute(db.select(Category).order_by(Category.name)).scalars().all()
    ordered_product_ids = set(
        db.session.execute(db.select(OrderItem.product_id).distinct()).scalars().all()
    )

    return render_template(
        "admin/products.html",
        pagination=pagination,
        products=pagination.items,
        categories=categories,
        ordered_product_ids=ordered_product_ids,
        q=q,
        selected_category_id=category_id,
        stock_filter=stock_filter,
    )


@app.route("/admin/products/new", methods=["GET", "POST"])
@admin_required
def admin_product_new():
    form = ProductForm()
    form.category_id.choices = [
        (c.id, c.name) for c in db.session.execute(db.select(Category).order_by(Category.name)).scalars().all()
    ]

    if form.validate_on_submit():
        filename = save_image_file(form.image.data) if form.image.data else None
        product = Product(
            name=form.name.data.strip(),
            brand=form.brand.data.strip(),
            category_id=form.category_id.data,
            sizes=form.sizes.data.strip() or "S, M, L, XL",
            color=form.color.data.strip(),
            material=form.material.data.strip() if form.material.data else "Cotton 100%",
            price=form.price.data,
            stock=form.stock.data,
            description=form.description.data,
            image=filename,
        )
        db.session.add(product)
        db.session.commit()
        flash(f"Đã thêm sản phẩm mới: '{product.name}'.", "success")
        return redirect(url_for("admin_products"))

    return render_template("admin/product_form.html", form=form, product=None)


@app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_product_edit(product_id):
    product = db.get_or_404(Product, product_id)
    form = ProductForm(product_id=product.id, obj=product)
    form.category_id.choices = [
        (c.id, c.name) for c in db.session.execute(db.select(Category).order_by(Category.name)).scalars().all()
    ]

    if form.validate_on_submit():
        product.name = form.name.data.strip()
        product.brand = form.brand.data.strip()
        product.category_id = form.category_id.data
        product.sizes = form.sizes.data.strip() or "S, M, L, XL"
        product.color = form.color.data.strip()
        product.material = form.material.data.strip() if form.material.data else "Cotton 100%"
        product.price = form.price.data
        product.stock = form.stock.data
        product.description = form.description.data

        if form.image.data:
            delete_image_file(product.image)
            product.image = save_image_file(form.image.data)

        db.session.commit()
        flash(f"Đã cập nhật sản phẩm: '{product.name}'.", "success")
        return redirect(url_for("admin_products"))

    return render_template("admin/product_form.html", form=form, product=product)


@app.post("/admin/products/<int:product_id>/delete")
@admin_required
def admin_product_delete(product_id):
    product = db.get_or_404(Product, product_id)
    has_orders = db.session.scalar(
        db.select(func.count(OrderItem.id)).where(OrderItem.product_id == product.id)
    ) or 0

    if has_orders > 0:
        flash(f"Không thể xoá '{product.name}' vì sản phẩm đã có trong đơn hàng!", "danger")
        return redirect(url_for("admin_products"))

    delete_image_file(product.image)
    db.session.delete(product)
    db.session.commit()
    flash(f"Đã xoá sản phẩm '{product.name}'.", "success")
    return redirect(url_for("admin_products"))


@app.route("/admin/categories", methods=["GET", "POST"])
@admin_required
def admin_categories():
    edit_id = request.args.get("edit_id", type=int) or request.form.get("edit_id", type=int)
    edit_cat = db.session.get(Category, edit_id) if edit_id else None

    form = CategoryForm(category_id=edit_id, obj=edit_cat if request.method == "GET" else None)

    if form.validate_on_submit():
        if edit_cat:
            edit_cat.name = form.name.data.strip()
            edit_cat.description = form.description.data.strip() if form.description.data else None
            db.session.commit()
            flash("Cập nhật danh mục thành công!", "success")
        else:
            new_cat = Category(
                name=form.name.data.strip(),
                description=form.description.data.strip() if form.description.data else None,
            )
            db.session.add(new_cat)
            db.session.commit()
            flash("Đã thêm danh mục thời trang mới!", "success")
        return redirect(url_for("admin_categories"))

    rows = db.session.execute(
        db.select(Category, func.count(Product.id).label("product_count"))
        .outerjoin(Product, Category.id == Product.category_id)
        .group_by(Category.id)
        .order_by(Category.id.asc())
    ).all()

    return render_template("admin/categories.html", rows=rows, form=form, edit_cat=edit_cat)


@app.post("/admin/categories/<int:cat_id>/delete")
@admin_required
def admin_category_delete(cat_id):
    cat = db.get_or_404(Category, cat_id)
    product_count = db.session.scalar(
        db.select(func.count(Product.id)).where(Product.category_id == cat.id)
    ) or 0

    if product_count > 0:
        flash(f'Không thể xoá "{cat.name}": còn {product_count} sản phẩm.', "danger")
        return redirect(url_for("admin_categories"))

    db.session.delete(cat)
    db.session.commit()
    flash(f'Đã xoá danh mục "{cat.name}".', "success")
    return redirect(url_for("admin_categories"))


@app.get("/admin/orders")
@admin_required
def admin_orders():
    status_filter = request.args.get("status", "")
    q = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)

    status_counts_raw = db.session.execute(
        db.select(Order.status, func.count(Order.id)).group_by(Order.status)
    ).all()
    counts_map = dict(status_counts_raw)
    total_all_orders = sum(counts_map.values())

    stmt = db.select(Order).order_by(Order.id.desc())
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    if q:
        clean_id = q.lstrip("#")
        conditions = [
            Order.customer_name.ilike(f"%{q}%"),
            Order.phone.ilike(f"%{q}%"),
        ]
        if clean_id.isdigit():
            conditions.append(Order.id == int(clean_id))
        stmt = stmt.where(or_(*conditions))

    filtered_orders_all = db.session.execute(stmt).scalars().all()
    filtered_count = len(filtered_orders_all)
    filtered_total_value = sum(o.total_amount for o in filtered_orders_all)

    pagination = db.paginate(stmt, page=page, per_page=10, error_out=False)

    return render_template(
        "admin/orders.html",
        pagination=pagination,
        orders=pagination.items,
        status_filter=status_filter,
        q=q,
        counts_map=counts_map,
        total_all_orders=total_all_orders,
        filtered_count=filtered_count,
        filtered_total_value=filtered_total_value,
    )


@app.route("/admin/orders/<int:order_id>", methods=["GET", "POST"])
@admin_required
def admin_order_detail(order_id):
    order = db.get_or_404(Order, order_id)
    next_status_map = {
        "Chờ xác nhận": "Đang giao",
        "Đang giao": "Hoàn tất",
    }

    if request.method == "POST":
        if order.status in ["Hoàn tất", "Đã huỷ"]:
            flash("Đơn hàng đã kết thúc, không thể thay đổi trạng thái.", "danger")
            return redirect(url_for("admin_order_detail", order_id=order.id))

        action = request.form.get("action")

        if action == "advance":
            target_status = request.form.get("status")
            expected_next = next_status_map.get(order.status)

            if target_status != expected_next:
                flash("Chuyển trạng thái không hợp lệ!", "danger")
                return redirect(url_for("admin_order_detail", order_id=order.id))

            order.status = target_status
            db.session.add(
                OrderHistory(
                    order_id=order.id,
                    status=target_status,
                    label=target_status,
                    created_at=datetime.now(),
                )
            )
            db.session.commit()
            flash(f"Đã cập nhật trạng thái đơn #{order.id} sang '{target_status}'.", "success")

        elif action == "cancel":
            for item in order.items:
                item.product.stock += item.quantity

            order.status = "Đã huỷ"
            db.session.add(
                OrderHistory(
                    order_id=order.id,
                    status="Đã huỷ",
                    label="Đã huỷ",
                    created_at=datetime.now(),
                )
            )
            db.session.commit()
            flash(f"Đã huỷ đơn hàng #{order.id} và hoàn lại tồn kho.", "warning")

        return redirect(url_for("admin_order_detail", order_id=order.id))

    next_status = next_status_map.get(order.status)
    reached_statuses = {h.status for h in order.histories}

    return render_template(
        "admin/order_detail.html",
        order=order,
        next_status=next_status,
        reached_statuses=reached_statuses,
    )


if __name__ == "__main__":
    app.run(debug=True)