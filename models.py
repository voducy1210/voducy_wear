from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    role = db.Column(db.String(20), default="customer", nullable=False)  # 'admin' hoặc 'customer'
    created_at = db.Column(db.DateTime, default=datetime.now)

    orders = db.relationship("Order", backref="user", lazy=True)
    wishlists = db.relationship("Wishlist", backref="user", lazy=True, cascade="all, delete-orphan")

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=True)

    products = db.relationship("Product", backref="category", lazy=True)


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    brand = db.Column(db.String(100), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
    sizes = db.Column(db.String(100), default="S, M, L, XL")
    color = db.Column(db.String(60), default="Đen")
    material = db.Column(db.String(100), default="Cotton 100%")
    price = db.Column(db.Integer, nullable=False)
    stock = db.Column(db.Integer, default=10, nullable=False)
    description = db.Column(db.Text, nullable=True)
    image = db.Column(db.String(255), nullable=True)

    def size_list(self):
        items = [s.strip() for s in (self.sizes or "Freesize").split(",") if s.strip()]
        return items if items else ["Freesize"]


class Wishlist(db.Model):
    __tablename__ = "wishlists"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    product = db.relationship("Product")

    __table_args__ = (
        db.UniqueConstraint("user_id", "product_id", name="uq_user_product_wishlist"),
    )


class Order(db.Model):
    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    customer_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(120), nullable=True)
    address = db.Column(db.String(255), nullable=False)
    note = db.Column(db.Text, nullable=True)
    payment_method = db.Column(db.String(50), default="COD")
    shipping_fee = db.Column(db.Integer, default=30000)
    total_amount = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(50), default="Chờ xác nhận")
    created_at = db.Column(db.DateTime, default=datetime.now)

    items = db.relationship("OrderItem", backref="order", lazy=True, cascade="all, delete-orphan")
    histories = db.relationship(
        "OrderHistory",
        backref="order",
        lazy=True,
        order_by="OrderHistory.id.asc()",
        cascade="all, delete-orphan",
    )


class OrderItem(db.Model):
    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    size = db.Column(db.String(20), default="M", nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Integer, nullable=False)

    product = db.relationship("Product")


class OrderHistory(db.Model):
    __tablename__ = "order_histories"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    status = db.Column(db.String(50), nullable=False)
    label = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)


def seed_data():
    if db.session.scalar(db.select(db.func.count(User.id))) == 0:
        admin = User(
            full_name="Quản Trị Viên VODUCY",
            email="admin@dyfashion.vn",
            phone="0905000111",
            address="TP. Huế",
            role="admin",
        )
        admin.set_password("admin123")

        customer = User(
            full_name="Nguyễn Minh Anh",
            email="khach@dyfashion.vn",
            phone="0912345678",
            address="25 Lê Lợi, TP. Huế",
            role="customer",
        )
        customer.set_password("123456")

        db.session.add_all([admin, customer])
        db.session.commit()

    if db.session.scalar(db.select(db.func.count(Category.id))) == 0:
        cats = [
            Category(name="Áo Thun & Polo", description="Áo thun cổ tròn, áo polo thoáng mát mặc hằng ngày"),
            Category(name="Áo Khoác & Hoodie", description="Áo khoác gió, hoodie nỉ bông, cardigan thu đông"),
            Category(name="Quần Jeans & Kaki", description="Quần jeans ống suông, quần kaki chinos đứng form"),
            Category(name="Phụ Kiện Thời Trang", description="Mũ lưỡi trai, túi đeo chéo, thắt lưng da"),
        ]
        db.session.add_all(cats)
        db.session.commit()

        sample_products = [
            Product(
                name="Áo Thun Boxy Essential Oversize",
                brand="VODUCY Studio",
                category_id=cats[0].id,
                sizes="S, M, L, XL",
                color="Đen Wash",
                material="Cotton 2 chiều 250gsm",
                price=249000,
                stock=18,
                description="Form boxy trẻ trung, vải cotton dày dặn thấm hút mồ hôi tốt, không xù lông sau khi giặt.",
            ),
            Product(
                name="Áo Polo Pique Phối Cổ Minimal",
                brand="Coolmate",
                category_id=cats[0].id,
                sizes="M, L, XL",
                color="Xanh Rêu",
                material="Vải cá sấu Cotton Spandex",
                price=320000,
                stock=12,
                description="Thiết kế cổ dệt bo đứng form lịch sự, phù hợp đi học, đi làm và dạo phố.",
            ),
            Product(
                name="Áo Hoodie Nỉ Bông Signature",
                brand="Levents",
                category_id=cats[1].id,
                sizes="M, L, XL",
                color="Xám Tiêu",
                material="Nỉ chân cua 380gsm",
                price=490000,
                stock=4,
                description="Mũ 2 lớp dày dặn, bo tay co giãn tốt, hình thêu ngực sắc nét.",
            ),
            Product(
                name="Áo Khoác Dù Chống Nắng Techwear",
                brand="DirtyCoins",
                category_id=cats[1].id,
                sizes="S, M, L",
                color="Đen Phối Xám",
                material="Vải dù trượt nước 2 lớp",
                price=550000,
                stock=9,
                description="Cản gió, trượt nước nhẹ, có túi khoá kéo trong tiện lợi khi di chuyển ngoài trời.",
            ),
            Product(
                name="Quần Jeans Straight Fit Vintage",
                brand="Yame",
                category_id=cats[2].id,
                sizes="29, 30, 31, 32",
                color="Xanh Indigo",
                material="Denim 13oz không co giãn",
                price=460000,
                stock=15,
                description="Dáng ống suông cổ điển tôn dáng, đường may chỉ nổi chắc chắn.",
            ),
            Product(
                name="Mũ Lưỡi Trai Thêu Logo 3D",
                brand="VODUCY Studio",
                category_id=cats[3].id,
                sizes="Freesize",
                color="Kem Be",
                material="Kaki Cotton thoáng khí",
                price=165000,
                stock=3,
                description="Khoá kim loại điều chỉnh linh hoạt vòng đầu, form mũ mềm ôm tự nhiên.",
            ),
        ]
        db.session.add_all(sample_products)
        db.session.commit()