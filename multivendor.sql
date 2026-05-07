-- CREATE DATABASE multivendor;
USE multivendor;

-- CREATE TABLE Users(
--     user_id INT PRIMARY KEY AUTO_INCREMENT,
--     name VARCHAR(100) NOT NULL,
--     email VARCHAR(150) UNIQUE NOT NULL,
--     username VARCHAR(100) UNIQUE NOT NULL,
--     password_hash VARCHAR(255) NOT NULL,
--     role ENUM('admin', 'vendor', 'customer') NOT NULL,
--     created_at DATETIME DEFAULT CURRENT_TIMESTAMP
-- );

-- CREATE TABLE admin(
-- 	user_id INT PRIMARY KEY AUTO_INCREMENT,
--     username VARCHAR(100),
--     password_hash VARCHAR(255) NOT NULL
--     );
    
INSERT INTO admin (username, password_hash)
VALUES ('admin','Admin123');

-- CREATE TABLE Vendors(
--     vendor_id INT PRIMARY KEY,
--     user_id INT UNIQUE,
--     FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE
-- );

-- CREATE TABLE Products(
--     product_id INT PRIMARY KEY AUTO_INCREMENT,
--     vendor_id INT NOT NULL,
--     title VARCHAR(200) NOT NULL,
--     description TEXT,
--     warranty_months INT NULL,
--     price DECIMAL(10,2) NOT NULL,
--     stock INT DEFAULT 0,
--     created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
--     FOREIGN KEY (vendor_id) REFERENCES Users(user_id)
-- );

-- CREATE TABLE Product_Images(
--     image_id INT PRIMARY KEY AUTO_INCREMENT,
--     product_id INT,
--     image_url TEXT,
--     FOREIGN KEY (product_id) REFERENCES Products(product_id) ON DELETE CASCADE
-- );

-- CREATE TABLE Product_Variants(
--     variant_id INT PRIMARY KEY AUTO_INCREMENT,
--     product_id INT,
--     color VARCHAR(50),
--     size VARCHAR(50),
--     stock INT DEFAULT 0,
--     FOREIGN KEY (product_id) REFERENCES Products(product_id) ON DELETE CASCADE
-- );

-- CREATE TABLE Discounts(
--     discount_id INT PRIMARY KEY AUTO_INCREMENT,
--     product_id INT,
--     old_price DECIMAL(10,2),
--     new_price DECIMAL(10,2),
--     start_time DATETIME NULL,
--     end_time DATETIME NULL,
--     FOREIGN KEY (product_id) REFERENCES Products(product_id) ON DELETE CASCADE
-- );

-- CREATE TABLE Cart(
--     cart_id INT PRIMARY KEY AUTO_INCREMENT,
--     user_id INT UNIQUE,
--     FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE
-- );

-- CREATE TABLE Cart_Items(
--     cart_item_id INT PRIMARY KEY AUTO_INCREMENT,
--     cart_id INT,
--     product_id INT,
--     variant_id INT,
--     quantity INT NOT NULL,
--     FOREIGN KEY (cart_id) REFERENCES Cart(cart_id) ON DELETE CASCADE,
--     FOREIGN KEY (product_id) REFERENCES Products(product_id),
--     FOREIGN KEY (variant_id) REFERENCES Product_Variants(variant_id)
-- );

-- CREATE TABLE Orders(
--     order_id INT PRIMARY KEY AUTO_INCREMENT,
--     customer_id INT,
--     order_date DATETIME DEFAULT CURRENT_TIMESTAMP,
--     total_price DECIMAL(10,2),
--     status ENUM('pending', 'confirmed', 'handover', 'shipped') DEFAULT 'pending',
--     FOREIGN KEY (customer_id) REFERENCES Users(user_id)
-- );

-- CREATE TABLE Order_Items(
--     order_item_id INT PRIMARY KEY AUTO_INCREMENT,
--     order_id INT,
--     product_id INT,
--     vendor_id INT,
--     variant_id INT,
--     quantity INT,
--     price DECIMAL(10,2),
--     FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE CASCADE,
--     FOREIGN KEY (product_id) REFERENCES Products(product_id),
--     FOREIGN KEY (vendor_id) REFERENCES Users(user_id),
--     FOREIGN KEY (variant_id) REFERENCES Product_Variants(variant_id)
-- );

-- CREATE TABLE Reviews(
--     review_id INT PRIMARY KEY AUTO_INCREMENT,
--     product_id INT,
--     customer_id INT,
--     rating INT CHECK (rating BETWEEN 1 AND 5),
--     description TEXT,
--     image_url TEXT,
--     created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
--     FOREIGN KEY (product_id) REFERENCES Products(product_id),
--     FOREIGN KEY (customer_id) REFERENCES Users(user_id)
-- );

-- CREATE TABLE Complaints(
--     complaint_id INT PRIMARY KEY AUTO_INCREMENT,
--     order_item_id INT,
--     customer_id INT,
--     type ENUM('return','refund','warranty'),
--     title VARCHAR(200),
--     description TEXT,
--     image_url TEXT,
--     status ENUM('pending', 'rejected', 'confirmed', 'processing', 'complete') DEFAULT 'pending',
--     created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
--     FOREIGN KEY (order_item_id) REFERENCES Order_Items(order_item_id),
--     FOREIGN KEY (customer_id) REFERENCES Users(user_id)
-- );

-- CREATE TABLE Messages(
--     message_id INT PRIMARY KEY AUTO_INCREMENT,
--     sender_id INT,
--     receiver_id INT,
--     complaint_id INT NULL,
--     message_text TEXT,
--     image_url TEXT,
--     sent_at DATETIME DEFAULT CURRENT_TIMESTAMP,
--     FOREIGN KEY (sender_id) REFERENCES Users(user_id),
--     FOREIGN KEY (receiver_id) REFERENCES Users(user_id),
--     FOREIGN KEY (complaint_id) REFERENCES Complaints(complaint_id)
-- );