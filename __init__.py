
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session,make_response
)
from flask_mysqldb import MySQL
from werkzeug.security import generate_password_hash, check_password_hash
from decimal import Decimal, InvalidOperation
from config import Config
import os
import csv
import io

mysql = MySQL()


def create_app():
    BASE_DIR = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..")
    )

    app = Flask(
        __name__,
        template_folder=os.path.join(BASE_DIR, "templates"),
        static_folder=os.path.join(BASE_DIR, "static")
    )

    app.config["SECRET_KEY"] = Config.SECRET_KEY
    app.config["MYSQL_HOST"] = Config.MYSQL_HOST
    app.config["MYSQL_USER"] = Config.MYSQL_USER
    app.config["MYSQL_PASSWORD"] = Config.MYSQL_PASSWORD
    app.config["MYSQL_DB"] = Config.MYSQL_DB
    app.config["MYSQL_PORT"] = Config.MYSQL_PORT

    mysql.init_app(app)

    def get_amount(value):
        try:
            amount = Decimal(value).quantize(Decimal("0.01"))
            if not amount.is_finite() or amount <= 0:
                return None
            if amount > Decimal("1000000.00"):
                return None
            return amount
        except (InvalidOperation, TypeError, ValueError):
            return None

    def get_account(cursor, user_id, lock=False):
        query = """
            SELECT account_id, balance
            FROM accounts
            WHERE user_id = %s
        """
        if lock:
            query += " FOR UPDATE"
        cursor.execute(query, (user_id,))
        return cursor.fetchone()

    @app.route("/")
    def home():
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    # REGISTRATION
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            full_name = request.form["full_name"].strip()
            email = request.form["email"].strip().lower()
            phone = request.form["phone"].strip()
            password = request.form["password"]

            if not full_name or not email or not phone or len(password) < 8:
                flash("Enter all details. Password must have at least 8 characters.")
                return redirect(url_for("register"))

            cursor = mysql.connection.cursor()

            try:
                cursor.execute("""
                    INSERT INTO users
                    (full_name, email, phone, password)
                    VALUES (%s, %s, %s, %s)
                """, (
                    full_name, email, phone,
                    generate_password_hash(password)
                ))

                user_id = cursor.lastrowid
                account_number = f"DW{user_id:010d}"

                cursor.execute("""
                    INSERT INTO accounts
                    (user_id, account_number, balance)
                    VALUES (%s, %s, %s)
                """, (user_id, account_number, 0.00))

                mysql.connection.commit()
                flash("Registration successful! Please login.")
                return redirect(url_for("login"))

            except Exception as e:
                mysql.connection.rollback()
                print("Registration error:", repr(e))
                flash("Registration failed. Email may already exist.")

            finally:
                cursor.close()

        return render_template("register.html")

    # LOGIN
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form["email"].strip().lower()
            password = request.form["password"]

            cursor = mysql.connection.cursor()
            try:
                cursor.execute("""
                    SELECT user_id, full_name, password,role
                    FROM users WHERE email = %s
                """, (email,))

                user = cursor.fetchone()

                if user and check_password_hash(user[2], password):
                    session.clear()
                    session["user_id"] = user[0]
                    session["full_name"] = user[1]
                    session["role"] = user[3]
                    return redirect(url_for("dashboard"))

                flash("Invalid email or password.")

            finally:
                cursor.close()

        return render_template("login.html")

    # DASHBOARD
    @app.route("/dashboard")
    def dashboard():
        if "user_id" not in session:
            return redirect(url_for("login"))

        cursor = mysql.connection.cursor()
        try:
            cursor.execute("""
                SELECT u.full_name, a.balance
                FROM users u
                JOIN accounts a ON u.user_id = a.user_id
                WHERE u.user_id = %s
            """, (session["user_id"],))

            user = cursor.fetchone()

            if not user:
                flash("Wallet account not found. Please contact administrator.")
                return redirect(url_for("logout"))

            return render_template(
                "dashboard.html",
                name=user[0],
                balance=user[1]
            )
        finally:
            cursor.close()

    # ADD MONEY
    @app.route("/add-money", methods=["GET", "POST"])
    def add_money():
        if "user_id" not in session:
            return redirect(url_for("login"))

        if request.method == "POST":
            amount = get_amount(request.form.get("amount", ""))

            if amount is None:
                flash("Enter a valid amount greater than zero (maximum ₹10,00,000).")
                return redirect(url_for("add_money"))

            cursor = mysql.connection.cursor()
            try:
                cursor.execute("START TRANSACTION")

                account = get_account(cursor, session["user_id"], lock=True)

                if not account:
                    mysql.connection.rollback()
                    flash("Wallet account not found.")
                    return redirect(url_for("dashboard"))

                cursor.execute("""
                    UPDATE accounts
                    SET balance = balance + %s
                    WHERE account_id = %s
                """, (amount, account[0]))

                cursor.execute("""
                    INSERT INTO transactions
                    (account_id, transaction_type, amount, description)
                    VALUES (%s, 'credit', %s, %s)
                """, (account[0], amount, "Money added to wallet (simulated payment)"))

                mysql.connection.commit()
                flash(f"₹{amount:.2f} added successfully!")
                return redirect(url_for("dashboard"))

            except Exception as e:
                mysql.connection.rollback()
                print("Add money error:", repr(e))
                flash("Unable to add money. Please try again.")
            finally:
                cursor.close()

        return render_template("add_money.html")

    # SEND MONEY
    @app.route("/send-money", methods=["GET", "POST"])
    def send_money():
        if "user_id" not in session:
            return redirect(url_for("login"))

        if request.method == "POST":
            recipient_email = request.form.get("email", "").strip().lower()
            amount = get_amount(request.form.get("amount", ""))

            if not recipient_email or amount is None:
                flash("Enter a valid recipient email and amount.")
                return redirect(url_for("send_money"))

            cursor = mysql.connection.cursor()

            try:
                cursor.execute("START TRANSACTION")

                cursor.execute("""
                    SELECT user_id
                    FROM users
                    WHERE email = %s
                """, (recipient_email,))

                recipient = cursor.fetchone()

                if not recipient:
                    mysql.connection.rollback()
                    flash("Recipient is not registered.")
                    return redirect(url_for("send_money"))

                recipient_id = recipient[0]
                sender_id = session["user_id"]

                if recipient_id == sender_id:
                    mysql.connection.rollback()
                    flash("You cannot send money to yourself.")
                    return redirect(url_for("send_money"))

                # Lock both accounts in a consistent order.
                cursor.execute("""
                    SELECT account_id, user_id, balance
                    FROM accounts
                    WHERE user_id IN (%s, %s)
                    ORDER BY user_id
                    FOR UPDATE
                """, (sender_id, recipient_id))

                accounts = cursor.fetchall()
                account_map = {row[1]: row for row in accounts}

                if sender_id not in account_map or recipient_id not in account_map:
                    mysql.connection.rollback()
                    flash("Sender or recipient wallet not found.")
                    return redirect(url_for("send_money"))

                sender = account_map[sender_id]
                receiver = account_map[recipient_id]

                if Decimal(str(sender[2])) < amount:
                    mysql.connection.rollback()
                    flash("Insufficient wallet balance.")
                    return redirect(url_for("send_money"))

                cursor.execute("""
                    UPDATE accounts
                    SET balance = balance - %s
                    WHERE account_id = %s
                """, (amount, sender[0]))

                cursor.execute("""
                    UPDATE accounts
                    SET balance = balance + %s
                    WHERE account_id = %s
                """, (amount, receiver[0]))

                cursor.execute("""
                    INSERT INTO transactions
                    (account_id, transaction_type, amount, description)
                    VALUES (%s, 'debit', %s, %s)
                """, (
                    sender[0], amount,
                    f"Money sent to {recipient_email}"
                ))

                cursor.execute("""
                    INSERT INTO transactions
                    (account_id, transaction_type, amount, description)
                    VALUES (%s, 'credit', %s, %s)
                """, (
                    receiver[0], amount,
                    f"Money received from {session.get('full_name', 'user')}"
                ))

                mysql.connection.commit()
                flash(f"₹{amount:.2f} sent successfully!")
                return redirect(url_for("dashboard"))

            except Exception as e:
                mysql.connection.rollback()
                print("Send money error:", repr(e))
                flash("Transfer failed. Please try again.")
            finally:
                cursor.close()

        return render_template("transfer.html")

   
    # TRANSACTION HISTORY WITH SEARCH AND FILTER
    @app.route("/transactions")
    def transactions():
        if "user_id" not in session:
            return redirect(url_for("login"))

        search = request.args.get("q", "").strip()
        transaction_type = request.args.get("type", "all")

        if transaction_type not in ("all", "credit", "debit"):
            transaction_type = "all"

        cursor = mysql.connection.cursor()

        try:
            account = get_account(cursor, session["user_id"])

            if not account:
                flash("Wallet account not found.")
                return redirect(url_for("dashboard"))

            sql = """
                SELECT transaction_type, amount,
                       transaction_date, description
                FROM transactions
                WHERE account_id = %s
            """
            params = [account[0]]

            if transaction_type in ("credit", "debit"):
                sql += " AND transaction_type = %s"
                params.append(transaction_type)

            if search:
                sql += " AND description LIKE %s"
                params.append("%" + search + "%")

            sql += """
                ORDER BY transaction_date DESC, transaction_id DESC
            """

            cursor.execute(sql, tuple(params))
            records = cursor.fetchall()

            return render_template(
                "history.html",
                transactions=records,
                search=search,
                selected_type=transaction_type
            )

        finally:
            cursor.close()


                # PROFILE
    @app.route("/profile")
    def profile():
        if "user_id" not in session:
            return redirect(url_for("login"))

        cursor = mysql.connection.cursor()

        try:
            cursor.execute("""
                SELECT full_name, email, phone, created_at
                FROM users
                WHERE user_id = %s
            """, (session["user_id"],))

            user = cursor.fetchone()

            if not user:
                flash("User profile not found.")
                return redirect(url_for("dashboard"))

            return render_template("profile.html", user=user)

        finally:
            cursor.close()

    # ADMIN DASHBOARD
    @app.route("/admin")
    def admin():
        if "user_id" not in session:
            return redirect(url_for("login"))

        cursor = mysql.connection.cursor()

        try:
            cursor.execute(
                "SELECT role FROM users WHERE user_id = %s",
                (session["user_id"],)
            )

            result = cursor.fetchone()

            if not result or result[0] != "admin":
                flash("Access denied. Admin only.")
                return redirect(url_for("dashboard"))

            cursor.execute("SELECT COUNT(*) FROM users")
            total_users = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM transactions")
            total_transactions = cursor.fetchone()[0]

            cursor.execute("SELECT COALESCE(SUM(balance), 0) FROM accounts")
            total_balance = cursor.fetchone()[0]

            cursor.execute("""
                SELECT user_id, full_name, email, phone
                FROM users
                ORDER BY user_id DESC
            """)
            users = cursor.fetchall()

            return render_template(
                "admin.html",
                total_users=total_users,
                total_transactions=total_transactions,
                total_balance=total_balance,
                users=users
            )

        finally:
            cursor.close()

    # DOWNLOAD TRANSACTION HISTORY AS CSV
    @app.route("/download-transactions")
    def download_transactions():
        if "user_id" not in session:
            return redirect(url_for("login"))

        cursor = mysql.connection.cursor()

        try:
            account = get_account(cursor, session["user_id"])

            if not account:
                flash("Wallet account not found.")
                return redirect(url_for("dashboard"))

            cursor.execute("""
                SELECT transaction_type, amount,
                       transaction_date, description
                FROM transactions
                WHERE account_id = %s
                ORDER BY transaction_date DESC,
                         transaction_id DESC
            """, (account[0],))

            records = cursor.fetchall()

            output = io.StringIO()
            writer = csv.writer(output)

            writer.writerow([
                "Transaction Type",
                "Amount",
                "Date",
                "Description"
            ])

            for record in records:
                writer.writerow(record)

            response = make_response(output.getvalue())
            response.headers["Content-Type"] = "text/csv; charset=utf-8"
            response.headers["Content-Disposition"] = (
                "attachment; filename=my_transactions.csv"
            )

            return response

        finally:
            cursor.close()

    # EDIT PROFILE
    @app.route("/edit-profile", methods=["GET", "POST"])
    def edit_profile():
        if "user_id" not in session:
            return redirect(url_for("login"))

        cursor = mysql.connection.cursor()

        try:
            if request.method == "POST":
                full_name = request.form.get("full_name", "").strip()
                phone = request.form.get("phone", "").strip()

                if not full_name or not phone:
                    flash("Please fill in all fields.")
                    return redirect(url_for("edit_profile"))

                cursor.execute("""
                    UPDATE users
                    SET full_name = %s, phone = %s
                    WHERE user_id = %s
                """, (full_name, phone, session["user_id"]))

                mysql.connection.commit()
                session["full_name"] = full_name

                flash("Profile updated successfully!")
                return redirect(url_for("profile"))

            cursor.execute("""
                SELECT full_name, phone
                FROM users
                WHERE user_id = %s
            """, (session["user_id"],))

            user = cursor.fetchone()
            return render_template("edit_profile.html", user=user)

        except Exception as e:
            mysql.connection.rollback()
            print("Profile update error:", repr(e))
            flash("Unable to update profile.")
            return redirect(url_for("profile"))

        finally:
            cursor.close()


    # CHANGE PASSWORD
    @app.route("/change-password", methods=["GET", "POST"])
    def change_password():
        if "user_id" not in session:
            return redirect(url_for("login"))

        cursor = mysql.connection.cursor()

        try:
            if request.method == "POST":
                current_password = request.form.get("current_password", "")
                new_password = request.form.get("new_password", "")
                confirm_password = request.form.get("confirm_password", "")

                cursor.execute("""
                    SELECT password FROM users
                    WHERE user_id = %s
                """, (session["user_id"],))

                user = cursor.fetchone()

                if not user or not check_password_hash(
                    user[0], current_password
                ):
                    flash("Current password is incorrect.")
                    return redirect(url_for("change_password"))

                if len(new_password) < 8:
                    flash("New password must have at least 8 characters.")
                    return redirect(url_for("change_password"))

                if new_password != confirm_password:
                    flash("New passwords do not match.")
                    return redirect(url_for("change_password"))

                cursor.execute("""
                    UPDATE users
                    SET password = %s
                    WHERE user_id = %s
                """, (
                    generate_password_hash(new_password),
                    session["user_id"]
                ))

                mysql.connection.commit()
                flash("Password changed successfully!")
                return redirect(url_for("profile"))

            return render_template("change_password.html")

        except Exception as e:
            mysql.connection.rollback()
            print("Password change error:", repr(e))
            flash("Unable to change password.")
            return redirect(url_for("profile"))

        finally:
            cursor.close()



    # LOGOUT
    @app.route("/logout")
    def logout():
        session.clear()
        flash("You have logged out successfully.")
        return redirect(url_for("login"))

    return app
