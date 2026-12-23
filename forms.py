from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, PasswordField, IntegerField, TextAreaField, SelectField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, EqualTo, ValidationError
from models import db, User, Category


class RegisterForm(FlaskForm):
    full_name = StringField("Họ và tên", validators=[DataRequired("Vui lòng nhập họ tên"), Length(min=2, max=120)])
    email = StringField("Email đăng nhập", validators=[DataRequired("Vui lòng nhập email"), Length(max=120)])
    phone = StringField("Số điện thoại", validators=[DataRequired("Vui lòng nhập SĐT"), Length(min=9, max=15)])
    address = StringField("Địa chỉ giao hàng mặc định", validators=[DataRequired("Vui lòng nhập địa chỉ"), Length(max=255)])
    password = PasswordField("Mật khẩu", validators=[DataRequired("Vui lòng nhập mật khẩu"), Length(min=6, max=64)])
    confirm_password = PasswordField(
        "Xác nhận mật khẩu",
        validators=[DataRequired("Vui lòng nhập lại mật khẩu"), EqualTo("password", message="Mật khẩu xác nhận không khớp!")],
    )

    def validate_email(self, field):
        email_clean = field.data.strip().lower()
        if "@" not in email_clean or "." not in email_clean:
            raise ValidationError("Định dạng email không hợp lệ.")
        exists = db.session.scalar(db.select(User).where(User.email == email_clean))
        if exists:
            raise ValidationError("Email này đã được đăng ký tài khoản!")


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired("Vui lòng nhập email")])
    password = PasswordField("Mật khẩu", validators=[DataRequired("Vui lòng nhập mật khẩu")])


class CheckoutForm(FlaskForm):
    customer_name = StringField("Họ và tên người nhận", validators=[DataRequired("Vui lòng nhập họ tên"), Length(max=120)])
    phone = StringField("Số điện thoại", validators=[DataRequired("Vui lòng nhập số điện thoại"), Length(min=9, max=15)])
    email = StringField("Email nhận thông báo", validators=[Optional(), Length(max=120)])
    address = StringField("Địa chỉ giao hàng chi tiết", validators=[DataRequired("Vui lòng nhập địa chỉ"), Length(max=255)])
    payment_method = SelectField(
        "Phương thức thanh toán",
        choices=[
            ("COD", "Thanh toán khi nhận hàng (COD)"),
            ("BANK", "Chuyển khoản ngân hàng / VietQR"),
        ],
    )
    note = TextAreaField("Ghi chú đơn hàng", validators=[Optional(), Length(max=500)])


class ProductForm(FlaskForm):
    name = StringField("Tên sản phẩm", validators=[DataRequired("Vui lòng nhập tên sản phẩm"), Length(max=150)])
    brand = StringField("Thương hiệu", validators=[DataRequired("Vui lòng nhập thương hiệu"), Length(max=100)])
    category_id = SelectField("Danh mục thời trang", coerce=int, validators=[DataRequired()])
    sizes = StringField("Các kích cỡ (cách nhau dấu phẩy)", validators=[DataRequired("Ví dụ: S, M, L, XL"), Length(max=100)])
    color = StringField("Màu sắc", validators=[DataRequired("Vui lòng nhập màu sắc"), Length(max=60)])
    material = StringField("Chất liệu vải", validators=[Optional(), Length(max=100)])
    price = IntegerField("Giá bán (VNĐ)", validators=[DataRequired("Vui lòng nhập giá bán"), NumberRange(min=1000)])
    stock = IntegerField("Số lượng tồn kho", validators=[NumberRange(min=0)])
    image = FileField("Ảnh sản phẩm", validators=[FileAllowed(["jpg", "jpeg", "png", "webp"], "Chỉ hỗ trợ JPG, PNG, WEBP!")])
    description = TextAreaField("Mô tả chi tiết", validators=[Optional()])

    def __init__(self, product_id=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.product_id = product_id


class CategoryForm(FlaskForm):
    name = StringField("Tên danh mục", validators=[DataRequired("Vui lòng nhập tên danh mục"), Length(max=100)])
    description = StringField("Mô tả ngắn", validators=[Optional(), Length(max=255)])

    def __init__(self, category_id=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.category_id = category_id

    def validate_name(self, field):
        stmt = db.select(Category).where(Category.name == field.data.strip())
        if self.category_id:
            stmt = stmt.where(Category.id != self.category_id)
        if db.session.scalar(stmt):
            raise ValidationError("Tên danh mục này đã tồn tại!")