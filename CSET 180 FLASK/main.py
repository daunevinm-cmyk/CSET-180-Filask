from flask import Flask, render_template, request, redirect, session, jsonify
from sqlalchemy import create_engine, text
from functools import wraps
from datetime import datetime

app = Flask(__name__)
app.secret_key = "secret123"

conn_str = "mysql://root:cset155@localhost/multivendor"
engine = create_engine(conn_str, echo=True)

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated_function

def role_required(roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                return redirect('/login')
            if session.get('role') not in roles:
                return "Access denied", 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/signup')
def signup():
    return render_template('signup.html')

@app.route('/add_user', methods=['POST'])
def add_user():
    try:
        name = request.form.get('name')
        email = request.form.get('email')
        username = request.form.get('username')
        password = request.form.get('password')
        role = request.form.get('role', 'customer')
        
        print(f"Attempting to create user: {name}, {email}, {username}, {role}")
        
        if not all([name, email, username, password]):
            return "Missing required fields", 400
        
        with engine.connect() as conn:
            existing_user = conn.execute(
                text('SELECT * FROM Users WHERE email = :email OR username = :username'),
                {'email': email, 'username': username}
            ).mappings().first()
        
        if existing_user:
            return "Email or username already in use.", 400
        
        with engine.begin() as conn:
            insert_result = conn.execute(
                text('INSERT INTO Users (name, email, username, password_hash, role) VALUES (:name, :email, :username, :password, :role)'),
                {'name': name, 'email': email, 'username': username, 'password': password, 'role': role}
            )
            
            user_id = insert_result.lastrowid
            
            if not user_id:
                result = conn.execute(text('SELECT LAST_INSERT_ID() as user_id')).mappings().first()
                user_id = result['user_id'] if result else None
            
            if not user_id:
                result = conn.execute(
                    text('SELECT user_id FROM Users WHERE email = :email'),
                    {'email': email}
                ).mappings().first()
                user_id = result['user_id'] if result else None
            
            if not user_id:
                return "Failed to retrieve user ID after insertion", 500
            
            if role == 'vendor':
                conn.execute(
                    text('INSERT INTO Vendors (vendor_id, user_id) VALUES (:vendor_id, :user_id)'),
                    {'vendor_id': user_id, 'user_id': user_id}
                )
        
        session['user_id'] = user_id
        session['username'] = username
        session['email'] = email
        session['role'] = role
        session['name'] = name
        
        if role == 'customer':
            return redirect('/dashboard')
        elif role == 'vendor':
            return redirect('/vendor/dashboard')
        else:
            return redirect('/admin/dashboard')
    
    except Exception as e:
        print(f"Error in add_user: {str(e)}")
        import traceback
        traceback.print_exc()
        return f"An error occurred: {str(e)}", 500

@app.route('/login')
def login():
    return render_template('login.html')

@app.route('/user_login', methods=['POST'])
def user_login():
    email_or_username = request.form.get('email_or_username')
    password = request.form.get('password')
    
    if not email_or_username or not password:
        return redirect('/login?error=Please enter both email/username and password')
    
    with engine.connect() as conn:
        user = conn.execute(
            text('SELECT * FROM Users WHERE (email = :login OR username = :login) AND password_hash = :password'),
            {'login': email_or_username, 'password': password}
        ).mappings().first()
    
    if user:
        session['user_id'] = user['user_id']
        session['username'] = user['username']
        session['role'] = user['role']
        session['name'] = user['name']
        
        if user['role'] == 'customer':
            return redirect('/dashboard')
        elif user['role'] == 'vendor':
            return redirect('/vendor/dashboard')
        else:
            return redirect('/admin/dashboard')
    
    return redirect('/login?error=Invalid email/username or password')

@app.route('/dashboard')
@login_required
def customer_dashboard():
    if session.get('role') != 'customer':
        return redirect('/login')
    return render_template('customer_dashboard.html', user=session)

@app.route('/vendor/dashboard')
@login_required
@role_required(['vendor', 'admin'])
def vendor_dashboard():
    user_id = session['user_id']
    
    with engine.connect() as conn:
        products = conn.execute(
            text('SELECT * FROM Products WHERE vendor_id = :vendor_id ORDER BY created_at DESC'),
            {'vendor_id': user_id}
        ).mappings().all()
        
        orders = conn.execute(
            text('''
                SELECT oi.*, o.order_date, p.title, u.name as customer_name
                FROM Order_Items oi
                JOIN Orders o ON oi.order_id = o.order_id
                JOIN Products p ON oi.product_id = p.product_id
                JOIN Users u ON o.customer_id = u.user_id
                WHERE oi.vendor_id = :vendor_id
                ORDER BY o.order_date DESC
                LIMIT 10
            '''),
            {'vendor_id': user_id}
        ).mappings().all()
    
    return render_template('vendor_dashboard.html', products=products, orders=orders, user=session)

@app.route('/admin/dashboard')
@login_required
@role_required(['admin'])
def admin_dashboard():
    with engine.connect() as conn:
        users = conn.execute(text('SELECT * FROM Users')).mappings().all()
        products = conn.execute(text('SELECT * FROM Products ORDER BY created_at DESC LIMIT 10')).mappings().all()
        orders = conn.execute(text('SELECT * FROM Orders ORDER BY order_date DESC LIMIT 10')).mappings().all()
        complaints = conn.execute(text('SELECT * FROM Complaints WHERE status = "pending"')).mappings().all()

        admin_user = conn.execute(
            text("SELECT * FROM Users WHERE user_id = :id"),
            {"id": session["user_id"]}
        ).mappings().first()

    return render_template(
        'admin_dashboard.html',
        users=users,
        products=products,
        orders=orders,
        complaints=complaints,
        user=admin_user
    )

@app.route('/products')
def view_products():
    category = request.args.get('category')
    search = request.args.get('search')
    
    with engine.connect() as conn:
        # First get products with their average rating and review count
        rating_query = '''
            SELECT 
                p.product_id,
                COALESCE(AVG(r.rating), 0) as avg_rating,
                COUNT(DISTINCT r.review_id) as review_count
            FROM Products p
            LEFT JOIN Reviews r ON p.product_id = r.product_id
            GROUP BY p.product_id
        '''
        
        products_with_ratings = conn.execute(text(rating_query)).mappings().all()
        rating_map = {p['product_id']: p for p in products_with_ratings}
        
        # Main query without GROUP BY
        query = '''
            SELECT DISTINCT p.*, u.name as vendor_name,
                   d.discount_id, d.old_price, d.new_price, d.end_time, d.start_time,
                   CASE 
                       WHEN d.discount_id IS NOT NULL AND (d.end_time IS NULL OR d.end_time > NOW()) AND (d.start_time IS NULL OR d.start_time <= NOW())
                       THEN d.new_price
                       ELSE p.price
                   END as current_price,
                   CASE 
                       WHEN d.discount_id IS NOT NULL AND (d.end_time IS NULL OR d.end_time > NOW()) AND (d.start_time IS NULL OR d.start_time <= NOW())
                       THEN TRUE
                       ELSE FALSE
                   END as has_discount
            FROM Products p
            JOIN Users u ON p.vendor_id = u.user_id
            LEFT JOIN Discounts d ON p.product_id = d.product_id 
                AND (d.end_time IS NULL OR d.end_time > NOW())
                AND (d.start_time IS NULL OR d.start_time <= NOW())
            WHERE p.stock > 0
        '''
        params = {}
        
        if category:
            query += ' AND p.title LIKE :category'
            params['category'] = f'%{category}%'
        
        if search:
            query += ' AND (p.title LIKE :search OR p.description LIKE :search OR u.name LIKE :search)'
            params['search'] = f'%{search}%'
        
        query += ' ORDER BY p.created_at DESC'
        
        products = conn.execute(text(query), params).mappings().all()
        
        processed_products = {}
        for product in products:
            pid = product['product_id']
            if pid not in processed_products:
                has_active_discount = product['has_discount']
                discount_percent = 0
                
                if has_active_discount and product['old_price'] and product['old_price'] > 0:
                    discount_percent = round(((product['old_price'] - product['new_price']) / product['old_price']) * 100)
                
                processed_products[pid] = dict(product)
                processed_products[pid]['has_discount'] = has_active_discount
                processed_products[pid]['discount_percent'] = discount_percent
                
                # Add rating info
                rating_info = rating_map.get(pid, {})
                processed_products[pid]['avg_rating'] = float(rating_info.get('avg_rating', 0))
                processed_products[pid]['review_count'] = rating_info.get('review_count', 0)
            else:
                if product['has_discount'] and product['old_price'] and product['old_price'] > 0:
                    current_discount = round(((product['old_price'] - product['new_price']) / product['old_price']) * 100)
                    if current_discount > processed_products[pid]['discount_percent']:
                        processed_products[pid]['has_discount'] = True
                        processed_products[pid]['discount_percent'] = current_discount
                        processed_products[pid]['new_price'] = product['new_price']
                        processed_products[pid]['old_price'] = product['old_price']
        
        products_list = list(processed_products.values())
    
    return render_template('products.html', products=products_list)

@app.route('/api/product/<int:product_id>', methods=['GET'])
@login_required
def get_product_api(product_id):
    """API endpoint for getting product data as JSON"""
    try:
        with engine.connect() as conn:
            product = conn.execute(
                text('''
                    SELECT p.*, u.name as vendor_name,
                           d.discount_id, d.old_price, d.new_price, d.end_time, d.start_time,
                           CASE 
                               WHEN d.discount_id IS NOT NULL AND (d.end_time IS NULL OR d.end_time > NOW()) 
                               AND (d.start_time IS NULL OR d.start_time <= NOW())
                               THEN d.new_price
                               ELSE p.price
                           END as current_price,
                           CASE 
                               WHEN d.discount_id IS NOT NULL AND (d.end_time IS NULL OR d.end_time > NOW())
                               AND (d.start_time IS NULL OR d.start_time <= NOW())
                               THEN TRUE
                               ELSE FALSE
                           END as has_discount
                    FROM Products p
                    JOIN Users u ON p.vendor_id = u.user_id
                    LEFT JOIN Discounts d ON p.product_id = d.product_id 
                        AND (d.end_time IS NULL OR d.end_time > NOW())
                        AND (d.start_time IS NULL OR d.start_time <= NOW())
                    WHERE p.product_id = :product_id
                    LIMIT 1
                '''),
                {'product_id': product_id}
            ).mappings().first()
            
            if not product:
                return jsonify({"error": "Product not found"}), 404
            
            discount_percent = 0
            if product['has_discount'] and product['old_price'] and product['old_price'] > 0:
                discount_percent = round(((product['old_price'] - product['new_price']) / product['old_price']) * 100)
            
            product_dict = dict(product)
            product_dict['discount_percent'] = discount_percent
            
            for key, value in product_dict.items():
                if hasattr(value, '__class__') and value.__class__.__name__ == 'Decimal':
                    product_dict[key] = float(value)
            
            return jsonify(product_dict)
    
    except Exception as e:
        print(f"Error in get_product_api: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500
    
@app.route('/product/<int:product_id>')
def product_detail(product_id):
    with engine.connect() as conn:
        product = conn.execute(
            text('''
                SELECT p.*, u.name as vendor_name
                FROM Products p
                JOIN Users u ON p.vendor_id = u.user_id
                WHERE p.product_id = :product_id
            '''),
            {'product_id': product_id}
        ).mappings().first()
        
        if not product:
            return "Product not found", 404
        
        variants = conn.execute(
            text('SELECT * FROM Product_Variants WHERE product_id = :product_id'),
            {'product_id': product_id}
        ).mappings().all()
        
        images = conn.execute(
            text('SELECT * FROM Product_Images WHERE product_id = :product_id'),
            {'product_id': product_id}
        ).mappings().all()
        
        discount = conn.execute(
            text('''
                SELECT * FROM Discounts 
                WHERE product_id = :product_id 
                AND (end_time IS NULL OR end_time > NOW())
                AND (start_time IS NULL OR start_time <= NOW())
                ORDER BY discount_id DESC LIMIT 1
            '''),
            {'product_id': product_id}
        ).mappings().first()
        
        reviews = conn.execute(
            text('''
                SELECT r.*, u.name as reviewer_name
                FROM Reviews r
                JOIN Users u ON r.customer_id = u.user_id
                WHERE r.product_id = :product_id
                ORDER BY r.created_at DESC
            '''),
            {'product_id': product_id}
        ).mappings().all()
    
    discount_percent = None
    if discount and discount['old_price'] and discount['old_price'] > 0:
        discount_percent = round(((discount['old_price'] - discount['new_price']) / discount['old_price']) * 100)
    
    return render_template('product_detail.html', 
                         product=product, 
                         variants=variants, 
                         images=images, 
                         discount=discount,
                         discount_percent=discount_percent,
                         reviews=reviews)

@app.route('/add_product')
@login_required
@role_required(['vendor', 'admin'])
def add_product_form():
    return render_template('add_product.html')

@app.route('/api/product/add', methods=['POST'])
@login_required
@role_required(['vendor', 'admin'])
def add_product():
    try:
        data = request.get_json() if request.is_json else request.form
        
        # Use the logged-in user's ID as the vendor_id
        vendor_id = session['user_id']
        
        title = data.get('title')
        description = data.get('description')
        category = data.get('category', 'General')
        warranty_months = data.get('warranty_months')
        price = data.get('price')
        stock = data.get('stock', 0)
        
        discount_percent = data.get('discount_percent', 0)
        discount_end_time = data.get('discount_end_time')
        
        if not all([title, price]):
            return jsonify({'error': 'Missing required fields'}), 400
        
        try:
            price = float(price)
            stock = int(stock)
            if warranty_months:
                warranty_months = int(warranty_months)
        except (ValueError, TypeError) as e:
            return jsonify({'error': f'Invalid value: {str(e)}'}), 400
        
        with engine.begin() as conn:
            result = conn.execute(
                text('''
                    INSERT INTO Products (vendor_id, title, description, category, warranty_months, price, stock)
                    VALUES (:vendor_id, :title, :description, :category, :warranty, :price, :stock)
                '''),
                {
                    'vendor_id': vendor_id,
                    'title': title,
                    'description': description,
                    'category': category,
                    'warranty': warranty_months if warranty_months else None,
                    'price': price,
                    'stock': stock
                }
            )
            product_id = result.lastrowid
            
            if discount_percent and float(discount_percent) > 0:
                if float(discount_percent) > 90:
                    return jsonify({"error": "Discount cannot exceed 90%"}), 400
                
                discounted_price = price * (1 - float(discount_percent) / 100)
                
                conn.execute(
                    text('''
                        INSERT INTO Discounts (product_id, old_price, new_price, start_time, end_time)
                        VALUES (:pid, :old_price, :new_price, NOW(), :end_time)
                    '''),
                    {
                        'pid': product_id,
                        'old_price': price,
                        'new_price': discounted_price,
                        'end_time': discount_end_time if discount_end_time else None
                    }
                )
            
            colors = data.get('colors', [])
            sizes = data.get('sizes', [])
            
            for color in colors:
                if color.get('name'):
                    conn.execute(
                        text('INSERT INTO Product_Variants (product_id, color, size, stock) VALUES (:pid, :color, NULL, :stock)'),
                        {'pid': product_id, 'color': color['name'], 'stock': color.get('stock', 0)}
                    )
            
            for size in sizes:
                if size.get('name'):
                    conn.execute(
                        text('INSERT INTO Product_Variants (product_id, color, size, stock) VALUES (:pid, NULL, :size, :stock)'),
                        {'pid': product_id, 'size': size['name'], 'stock': size.get('stock', 0)}
                    )
        
        return jsonify({'success': True, 'product_id': product_id})
    
    except Exception as e:
        print(f"Error in add_product: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/cart')
@login_required
def view_cart():
    user_id = session['user_id']
    
    with engine.connect() as conn:
        cart = conn.execute(
            text('SELECT cart_id FROM Cart WHERE user_id = :user_id'),
            {'user_id': user_id}
        ).mappings().first()
        
        cart_items = []
        if cart:
            cart_items = conn.execute(
                text('''
                    SELECT ci.*, p.title, p.price, pv.color, pv.size,
                           d.new_price as discounted_price
                    FROM Cart_Items ci
                    JOIN Products p ON ci.product_id = p.product_id
                    LEFT JOIN Product_Variants pv ON ci.variant_id = pv.variant_id
                    LEFT JOIN Discounts d ON p.product_id = d.product_id 
                        AND (d.end_time IS NULL OR d.end_time > NOW())
                        AND (d.start_time IS NULL OR d.start_time <= NOW())
                    WHERE ci.cart_id = :cart_id
                '''),
                {'cart_id': cart['cart_id']}
            ).mappings().all()
    
    return render_template('cart.html', cart_items=cart_items)

@app.route('/api/cart/add', methods=['POST'])
@login_required
def add_to_cart():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided"}), 400
            
        user_id = session['user_id']
        product_id = data.get('product_id')
        variant_id = data.get('variant_id')
        quantity = data.get('quantity', 1)
        
        if not product_id:
            return jsonify({"error": "Product ID required"}), 400
        
        with engine.begin() as conn:
            product = conn.execute(
                text('''
                    SELECT p.product_id, p.price, p.stock, 
                           CASE 
                               WHEN d.new_price IS NOT NULL AND (d.end_time IS NULL OR d.end_time > NOW()) AND (d.start_time IS NULL OR d.start_time <= NOW())
                               THEN d.new_price
                               ELSE p.price
                           END as effective_price
                    FROM Products p
                    LEFT JOIN Discounts d ON p.product_id = d.product_id 
                        AND (d.end_time IS NULL OR d.end_time > NOW())
                        AND (d.start_time IS NULL OR d.start_time <= NOW())
                    WHERE p.product_id = :pid
                    LIMIT 1
                '''),
                {'pid': product_id}
            ).mappings().first()
            
            if not product:
                return jsonify({"error": "Product not found"}), 404
            
            if product['stock'] < quantity:
                return jsonify({"error": f"Insufficient stock. Only {product['stock']} available"}), 400
            
            cart = conn.execute(
                text('SELECT cart_id FROM Cart WHERE user_id = :user_id'),
                {'user_id': user_id}
            ).mappings().first()
            
            if not cart:
                result = conn.execute(
                    text('INSERT INTO Cart (user_id) VALUES (:user_id)'),
                    {'user_id': user_id}
                )
                cart_id = result.lastrowid
            else:
                cart_id = cart['cart_id']
            
            existing_item = conn.execute(
                text('''
                    SELECT cart_item_id, quantity 
                    FROM Cart_Items 
                    WHERE cart_id = :cart_id AND product_id = :product_id 
                    AND (variant_id = :variant_id OR (variant_id IS NULL AND :variant_id IS NULL))
                '''),
                {'cart_id': cart_id, 'product_id': product_id, 'variant_id': variant_id}
            ).mappings().first()
            
            if existing_item:
                new_quantity = existing_item['quantity'] + quantity
                if product['stock'] < new_quantity:
                    return jsonify({"error": f"Insufficient stock. Only {product['stock']} available"}), 400
                    
                conn.execute(
                    text('UPDATE Cart_Items SET quantity = :quantity WHERE cart_item_id = :id'),
                    {'quantity': new_quantity, 'id': existing_item['cart_item_id']}
                )
            else:
                conn.execute(
                    text('''
                        INSERT INTO Cart_Items (cart_id, product_id, variant_id, quantity) 
                        VALUES (:cart_id, :product_id, :variant_id, :quantity)
                    '''),
                    {'cart_id': cart_id, 'product_id': product_id, 'variant_id': variant_id, 'quantity': quantity}
                )
        
        return jsonify({'success': True, 'message': 'Item added to cart'})
    
    except Exception as e:
        print(f"Error in add_to_cart: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/cart/update', methods=['PUT'])
@login_required
def update_cart_item():
    data = request.get_json()
    cart_item_id = data.get('cart_item_id')
    quantity = data.get('quantity')
    
    if quantity < 1:
        return remove_cart_item(cart_item_id)
    
    with engine.begin() as conn:
        conn.execute(
            text('UPDATE Cart_Items SET quantity = :quantity WHERE cart_item_id = :id'),
            {'quantity': quantity, 'id': cart_item_id}
        )
    
    return jsonify({'success': True})

@app.route('/api/cart/remove/<int:cart_item_id>', methods=['DELETE'])
@login_required
def remove_cart_item(cart_item_id):
    with engine.begin() as conn:
        conn.execute(
            text('DELETE FROM Cart_Items WHERE cart_item_id = :id'),
            {'id': cart_item_id}
        )
    
    return jsonify({'success': True})

@app.route('/checkout')
@login_required
def checkout():
    user_id = session['user_id']
    
    with engine.connect() as conn:
        cart = conn.execute(
            text('SELECT cart_id FROM Cart WHERE user_id = :user_id'),
            {'user_id': user_id}
        ).mappings().first()
        
        cart_items = []
        if cart:
            cart_items = conn.execute(
                text('''
                    SELECT ci.*, p.title, p.price, pv.color, pv.size,
                           d.new_price as discounted_price
                    FROM Cart_Items ci
                    JOIN Products p ON ci.product_id = p.product_id
                    LEFT JOIN Product_Variants pv ON ci.variant_id = pv.variant_id
                    LEFT JOIN Discounts d ON p.product_id = d.product_id 
                        AND (d.end_time IS NULL OR d.end_time > NOW())
                        AND (d.start_time IS NULL OR d.start_time <= NOW())
                    WHERE ci.cart_id = :cart_id
                '''),
                {'cart_id': cart['cart_id']}
            ).mappings().all()
    
    return render_template('checkout.html', cart_items=cart_items)

@app.route('/api/order/place', methods=['POST'])
@login_required
def place_order():
    user_id = session['user_id']

    with engine.begin() as conn:
        cart = conn.execute(
            text("SELECT cart_id FROM Cart WHERE user_id = :uid"),
            {"uid": user_id}
        ).mappings().first()

        if not cart:
            return jsonify({"error": "Cart empty"}), 400

        cart_items = conn.execute(
            text("""
                SELECT ci.*, p.price, p.vendor_id, p.title,
                       d.new_price as discounted_price
                FROM Cart_Items ci
                JOIN Products p ON ci.product_id = p.product_id
                LEFT JOIN Discounts d ON p.product_id = d.product_id 
                    AND (d.end_time IS NULL OR d.end_time > NOW())
                    AND (d.start_time IS NULL OR d.start_time <= NOW())
                WHERE ci.cart_id = :cid
            """),
            {"cid": cart["cart_id"]}
        ).mappings().all()

        if not cart_items:
            return jsonify({"error": "Cart empty"}), 400

        total = 0
        for item in cart_items:
            item_price = item['discounted_price'] if item['discounted_price'] else item['price']
            total += float(item_price) * item['quantity']

        result = conn.execute(
            text("""
                INSERT INTO Orders (customer_id, total_price, status)
                VALUES (:uid, :total, 'pending')
            """),
            {"uid": user_id, "total": total}
        )

        order_id = result.lastrowid

        for item in cart_items:
            item_price = item['discounted_price'] if item['discounted_price'] else item['price']
            conn.execute(
                text("""
                    INSERT INTO Order_Items 
                    (order_id, product_id, vendor_id, quantity, price)
                    VALUES (:oid, :pid, :vid, :qty, :price)
                """),
                {
                    "oid": order_id,
                    "pid": item["product_id"],
                    "vid": item["vendor_id"],
                    "qty": item["quantity"],
                    "price": item_price
                }
            )

        conn.execute(
            text("DELETE FROM Cart_Items WHERE cart_id = :cid"),
            {"cid": cart["cart_id"]}
        )

    return jsonify({"success": True, "order_id": order_id})

@app.route('/my-orders')
@login_required
def my_orders():
    user_id = session['user_id']

    with engine.connect() as conn:
        orders = conn.execute(
            text("""
                SELECT order_id, order_date, status, total_price
                FROM Orders
                WHERE customer_id = :user_id
                ORDER BY order_date DESC
            """),
            {"user_id": user_id}
        ).mappings().all()

        order_list = []

        for order in orders:
            items = conn.execute(
                text("""
                    SELECT 
                        oi.order_item_id,
                        oi.product_id,
                        oi.quantity,
                        oi.price,
                        p.title AS product_name
                    FROM Order_Items oi
                    JOIN Products p ON oi.product_id = p.product_id
                    WHERE oi.order_id = :order_id
                """),
                {"order_id": order["order_id"]}
            ).mappings().all()

            order_data = {
                "order_id": order["order_id"],
                "order_date": order["order_date"],
                "status": order["status"],
                "total_price": float(order["total_price"]),
                "item_count": sum(item["quantity"] for item in items),
                "items": items
            }

            order_list.append(order_data)

    return render_template("my_orders.html", orders=order_list)

@app.route('/received-orders')
@login_required
@role_required(['vendor'])
def received_orders():
    vendor_id = session['user_id']
    
    with engine.connect() as conn:
        orders = conn.execute(
            text('''
                SELECT oi.*, o.order_date, o.status, o.customer_id, p.title, u.name as customer_name
                FROM Order_Items oi
                JOIN Orders o ON oi.order_id = o.order_id
                JOIN Products p ON oi.product_id = p.product_id
                JOIN Users u ON o.customer_id = u.user_id
                WHERE oi.vendor_id = :vendor_id
                ORDER BY o.order_date DESC
            '''),
            {'vendor_id': vendor_id}
        ).mappings().all()
    
    return render_template('received_orders.html', orders=orders)

@app.route('/api/order/status', methods=['PUT'])
@login_required
@role_required(['vendor', 'admin'])
def update_order_status():
    data = request.get_json()
    order_id = data.get('order_id')
    status = data.get('status')
    
    print(f"Updating order {order_id} to status {status}")  
    
    with engine.begin() as conn:
        result = conn.execute(
            text('UPDATE Orders SET status = :status WHERE order_id = :id'),
            {'status': status, 'id': order_id}
        )
        print(f"Rows affected: {result.rowcount}")  
    
    return jsonify({'success': True})

@app.route('/product/<int:product_id>/review', methods=['POST'])
@login_required
@role_required(['customer'])
def add_review(product_id):
    rating = request.form.get('rating')
    description = request.form.get('description')
    user_id = session['user_id']
    
    with engine.begin() as conn:
        conn.execute(
            text('INSERT INTO Reviews (product_id, customer_id, rating, description) VALUES (:pid, :cid, :rating, :desc)'),
            {'pid': product_id, 'cid': user_id, 'rating': rating, 'desc': description}
        )
    
    return redirect(f'/product/{product_id}')

@app.route('/complaints')
@login_required
def complaints():
    user_id = session['user_id']
    role = session['role']
    
    with engine.connect() as conn:
        if role == 'customer':
            complaints = conn.execute(
                text('SELECT * FROM Complaints WHERE customer_id = :user_id ORDER BY created_at DESC'),
                {'user_id': user_id}
            ).mappings().all()
        elif role == 'admin':
            complaints = conn.execute(
                text('SELECT * FROM Complaints ORDER BY created_at DESC'),
            ).mappings().all()
        else:
            complaints = []
    
    return render_template('complaints.html', complaints=complaints)

@app.route('/api/complaint/create', methods=['POST'])
@login_required
@role_required(['customer'])
def create_complaint():
    data = request.get_json()
    user_id = session['user_id']
    
    with engine.begin() as conn:
        conn.execute(
            text('''
                INSERT INTO Complaints (order_item_id, customer_id, type, title, description, status)
                VALUES (:order_item_id, :customer_id, :type, :title, :desc, 'pending')
            '''),
            {
                'order_item_id': data.get('order_item_id'),
                'customer_id': user_id,
                'type': data.get('type'),
                'title': data.get('title'),
                'desc': data.get('description')
            }
        )
    
    return jsonify({'success': True})

@app.route('/api/complaint/update', methods=['PUT'])
@login_required
@role_required(['admin'])
def update_complaint():
    data = request.get_json()
    
    with engine.begin() as conn:
        conn.execute(
            text('UPDATE Complaints SET status = :status WHERE complaint_id = :id'),
            {'status': data.get('status'), 'id': data.get('complaint_id')}
        )
    
    return jsonify({'success': True})

@app.route('/api/chat/send', methods=['POST'])
@login_required
def send_chat():
    data = request.get_json()
    sender_id = session['user_id']

    receiver_id = data.get("receiver_id")
    message = data.get("message")
    image_url = data.get("image_url")

    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO Messages 
                (sender_id, receiver_id, complaint_id, message_text, image_url)
                VALUES (:s, :r, NULL, :m, :img)
            """),
            {
                "s": sender_id,
                "r": receiver_id,
                "m": message,
                "img": image_url
            }
        )

    return jsonify({"success": True})
    
@app.route('/chat/messages/api/<int:receiver_id>')
@login_required
def get_chat_messages_api(receiver_id):
    user_id = session['user_id']
    
    with engine.connect() as conn:
        messages = conn.execute(
            text("""
                SELECT m.*, u.name AS sender_name
                FROM Messages m
                JOIN Users u ON m.sender_id = u.user_id
                WHERE m.complaint_id IS NULL
                AND (
                    (m.sender_id = :uid AND m.receiver_id = :rid)
                    OR
                    (m.sender_id = :rid AND m.receiver_id = :uid)
                )
                ORDER BY m.sent_at ASC
            """),
            {"uid": user_id, "rid": receiver_id}
        ).mappings().all()
    
    messages_list = []
    for m in messages:
        msg_dict = dict(m)
        if msg_dict.get('sent_at'):
            msg_dict['sent_at'] = msg_dict['sent_at'].isoformat()
        messages_list.append(msg_dict)
    
    return jsonify({"success": True, "messages": messages_list})

@app.route('/messages/<int:complaint_id>')
@login_required
def view_messages(complaint_id):
    user_id = session['user_id']
    
    with engine.connect() as conn:
        messages = conn.execute(
            text('''
                SELECT m.*, u1.name as sender_name, u2.name as receiver_name
                FROM Messages m
                JOIN Users u1 ON m.sender_id = u1.user_id
                JOIN Users u2 ON m.receiver_id = u2.user_id
                WHERE m.complaint_id = :complaint_id AND (m.sender_id = :user_id OR m.receiver_id = :user_id)
                ORDER BY m.sent_at ASC
            '''),
            {'complaint_id': complaint_id, 'user_id': user_id}
        ).mappings().all()
    
    return render_template('messages.html', messages=messages, complaint_id=complaint_id)

@app.route('/chat/<int:receiver_id>')
@login_required
def chat(receiver_id):
    user_id = session['user_id']

    with engine.connect() as conn:
        receiver = conn.execute(
            text("SELECT user_id, name, role FROM Users WHERE user_id = :id"),
            {"id": receiver_id}
        ).mappings().first()

        messages = conn.execute(
            text("""
                SELECT m.*, u.name AS sender_name
                FROM Messages m
                JOIN Users u ON m.sender_id = u.user_id
                WHERE m.complaint_id IS NULL
                AND (
                    (m.sender_id = :uid AND m.receiver_id = :rid)
                    OR
                    (m.sender_id = :rid AND m.receiver_id = :uid)
                )
                ORDER BY m.sent_at ASC
            """),
            {"uid": user_id, "rid": receiver_id}
        ).mappings().all()

    return render_template("chat.html", messages=messages, receiver=receiver)

@app.route('/users-to-chat')
@login_required
def users_to_chat():
    user_id = session['user_id']
    role = session['role']

    with engine.connect() as conn:

        if role == "customer":
            users = conn.execute(
                text("SELECT user_id, name, role FROM Users WHERE role IN ('admin','vendor')")
            ).mappings().all()

        elif role == "vendor":
            users = conn.execute(
                text("SELECT user_id, name, role FROM Users WHERE role IN ('admin','customer')")
            ).mappings().all()

        else:
            users = conn.execute(
                text("SELECT user_id, name, role FROM Users WHERE user_id != :id"),
                {"id": user_id}
            ).mappings().all()

    return render_template("chat_users.html", users=users)

@app.route('/cart-data')
@login_required
def cart_data():
    try:
        user_id = session.get('user_id')
        
        if not user_id:
            return jsonify({"error": "Not logged in"}), 401

        with engine.connect() as conn:
            cart = conn.execute(
                text('SELECT cart_id FROM Cart WHERE user_id = :user_id'),
                {'user_id': user_id}
            ).mappings().first()

            if not cart:
                return jsonify([])

            items = conn.execute(
                text('''
                    SELECT ci.cart_item_id, ci.quantity, p.title, 
                           CASE 
                               WHEN d.new_price IS NOT NULL AND (d.end_time IS NULL OR d.end_time > NOW()) AND (d.start_time IS NULL OR d.start_time <= NOW())
                               THEN d.new_price
                               ELSE p.price
                           END as price
                    FROM Cart_Items ci
                    JOIN Products p ON ci.product_id = p.product_id
                    LEFT JOIN Discounts d ON p.product_id = d.product_id 
                        AND (d.end_time IS NULL OR d.end_time > NOW())
                        AND (d.start_time IS NULL OR d.start_time <= NOW())
                    WHERE ci.cart_id = :cart_id
                '''),
                {'cart_id': cart['cart_id']}
            ).mappings().all()

        items_list = []
        for item in items:
            item_dict = dict(item)
            item_dict['price'] = float(item_dict['price'])
            items_list.append(item_dict)

        return jsonify(items_list)
    
    except Exception as e:
        print(f"Error in cart-data: {e}") 
        return jsonify({"error": str(e)}), 500

@app.route('/submit_review', methods=['POST'])
@login_required
@role_required(['customer'])
def submit_review():
    data = request.get_json()

    product_id = data.get('product_id')
    rating = data.get('rating')
    description = data.get('review')

    user_id = session['user_id']

    with engine.begin() as conn:
        conn.execute(
            text('INSERT INTO Reviews (product_id, customer_id, rating, description) VALUES (:pid, :cid, :rating, :desc)'),
            {
                'pid': product_id,
                'cid': user_id,
                'rating': rating,
                'desc': description
            }
        )

    return jsonify({'success': True})

@app.route('/api/product/update', methods=['PUT'])
@login_required
@role_required(['vendor', 'admin'])
def update_product():
    try:
        data = request.get_json()
        user_id = session['user_id']

        product_id = data.get('product_id')
        title = data.get('title')
        description = data.get('description')
        price = data.get('price')
        stock = data.get('stock')
        
        discount_percent = data.get('discount_percent', 0)
        discount_end_time = data.get('discount_end_time')
        remove_discount = data.get('remove_discount', False)

        with engine.begin() as conn:
            product_check = conn.execute(
                text("SELECT vendor_id FROM Products WHERE product_id = :pid"),
                {"pid": product_id}
            ).mappings().first()
            
            if not product_check or (session['role'] != 'admin' and product_check['vendor_id'] != user_id):
                return jsonify({"error": "Unauthorized"}), 403
            
            conn.execute(
                text("""
                    UPDATE Products
                    SET title = :title,
                        description = :description,
                        price = :price,
                        stock = :stock
                    WHERE product_id = :pid
                """),
                {
                    "title": title,
                    "description": description,
                    "price": price,
                    "stock": stock,
                    "pid": product_id
                }
            )
            
            if remove_discount:
                conn.execute(
                    text("""
                        UPDATE Discounts 
                        SET end_time = NOW() 
                        WHERE product_id = :pid 
                        AND (end_time IS NULL OR end_time > NOW())
                    """),
                    {"pid": product_id}
                )
            elif discount_percent and float(discount_percent) > 0:
                if float(discount_percent) > 90:
                    return jsonify({"error": "Discount cannot exceed 90%"}), 400
                
                discounted_price = float(price) * (1 - float(discount_percent) / 100)
                
                existing_discount = conn.execute(
                    text("""
                        SELECT discount_id FROM Discounts 
                        WHERE product_id = :pid 
                        AND (end_time IS NULL OR end_time > NOW())
                        ORDER BY discount_id DESC LIMIT 1
                    """),
                    {"pid": product_id}
                ).mappings().first()
                
                if existing_discount:
                    conn.execute(
                        text("""
                            UPDATE Discounts 
                            SET old_price = :old_price,
                                new_price = :new_price,
                                end_time = :end_time
                            WHERE discount_id = :discount_id
                        """),
                        {
                            "old_price": price,
                            "new_price": discounted_price,
                            "end_time": discount_end_time if discount_end_time else None,
                            "discount_id": existing_discount['discount_id']
                        }
                    )
                else:
                    conn.execute(
                        text("""
                            INSERT INTO Discounts (product_id, old_price, new_price, start_time, end_time)
                            VALUES (:pid, :old_price, :new_price, NOW(), :end_time)
                        """),
                        {
                            "pid": product_id,
                            "old_price": price,
                            "new_price": discounted_price,
                            "end_time": discount_end_time if discount_end_time else None
                        }
                    )

        return jsonify({"success": True})
    
    except Exception as e:
        print(f"Error in update_product: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/product/delete/<int:product_id>', methods=['DELETE'])
@login_required
@role_required(['vendor', 'admin'])
def delete_product(product_id):
    user_id = session['user_id']
    user_role = session['role']

    try:
        with engine.begin() as conn:
            if user_role == 'admin':
                product = conn.execute(
                    text("SELECT product_id FROM Products WHERE product_id = :pid"),
                    {"pid": product_id}
                ).mappings().first()
            else:
                product = conn.execute(
                    text("SELECT product_id FROM Products WHERE product_id = :pid AND vendor_id = :vendor_id"),
                    {"pid": product_id, "vendor_id": user_id}
                ).mappings().first()
            
            if not product:
                return jsonify({"error": "Product not found or unauthorized"}), 404

            conn.execute(
                text("DELETE ci FROM Cart_Items ci JOIN Products p ON ci.product_id = p.product_id WHERE p.product_id = :pid"),
                {"pid": product_id}
            )
            
            conn.execute(
                text("DELETE oi FROM Order_Items oi JOIN Products p ON oi.product_id = p.product_id WHERE p.product_id = :pid"),
                {"pid": product_id}
            )
            
            conn.execute(
                text("DELETE FROM Discounts WHERE product_id = :pid"),
                {"pid": product_id}
            )
            
            conn.execute(
                text("DELETE FROM Product_Variants WHERE product_id = :pid"),
                {"pid": product_id}
            )
            
            conn.execute(
                text("DELETE FROM Product_Images WHERE product_id = :pid"),
                {"pid": product_id}
            )
            
            conn.execute(
                text("DELETE FROM Reviews WHERE product_id = :pid"),
                {"pid": product_id}
            )
            
            result = conn.execute(
                text("DELETE FROM Products WHERE product_id = :pid"),
                {"pid": product_id}
            )
            
            if result.rowcount == 0:
                return jsonify({"error": "Product not found"}), 404
        
        return jsonify({"success": True, "message": "Product deleted successfully"})
    
    except Exception as e:
        print(f"Error in delete_product: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route('/product/<int:product_id>/reviews')
def product_reviews(product_id):
    with engine.connect() as conn:
        product = conn.execute(
            text("SELECT product_id, title FROM Products WHERE product_id = :id"),
            {"id": product_id}
        ).mappings().first()

        if not product:
            return "Product not found", 404

        reviews = conn.execute(
            text("""
                SELECT r.rating, r.description, r.created_at, u.name AS customer_name
                FROM Reviews r
                JOIN Users u ON r.customer_id = u.user_id
                WHERE r.product_id = :id
                ORDER BY r.created_at DESC
            """),
            {"id": product_id}
        ).mappings().all()

    return render_template("product_reviews.html",
                           product=product,
                           reviews=reviews)

def is_discount_active(discount):
    if not discount:
        return False
    
    from datetime import datetime
    now = datetime.now()
    
    if discount.get('start_time') and discount['start_time'] > now:
        return False
    
    if discount.get('end_time') and discount['end_time'] < now:
        return False
    
    return True

@app.context_processor
def utility_processor():
    from datetime import datetime
    return {
        'now': datetime.now(),
        'is_discount_active': is_discount_active
    }

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

if __name__ == '__main__':
    app.run(debug=True)