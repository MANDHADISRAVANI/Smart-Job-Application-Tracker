from flask import Flask, render_template, request, redirect, Response, session, url_for
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
import csv
import io
from functools import wraps
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "local-development-secret-key")


# Database Connection
def get_db_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "job_tracker")
    )


# Login Required
def login_required(route_function):

    @wraps(route_function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        return route_function(*args, **kwargs)

    return wrapper


# User Registration
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not name or not email:
            return render_template("register.html",
                                   error="Please enter your name and email.")

        if len(password) < 8:
            return render_template("register.html",
                                   error="Password must contain at least 8 characters.")

        password_hash = generate_password_hash(password)

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            query = """
                INSERT INTO users (name, email, password_hash)
                VALUES (%s, %s, %s)
            """

            cursor.execute(query, (name, email, password_hash))
            connection.commit()

            return redirect(url_for("login"))

        except mysql.connector.IntegrityError:
            return render_template("register.html",
                                   error="This email is already registered.")

        except mysql.connector.Error as error:
            print("Database Error:", error)
            return render_template("register.html",
                                   error="Registration failed. Please try again.")

        finally:
            if cursor:
                cursor.close()
            if connection and connection.is_connected():
                connection.close()

    return render_template("register.html")


# User Login
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].strip().lower()
        password = request.form["password"]

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user["password_hash"], password):

                session.clear()
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]

                return redirect("/")

            return render_template("login.html",
                                   error="Invalid email or password.")

        except mysql.connector.Error as error:
            print("Database Error:", error)
            return render_template("login.html",
                                   error="Login failed. Please try again.")

        finally:
            if cursor:
                cursor.close()
            if connection and connection.is_connected():
                connection.close()

    return render_template("login.html")


# User Logout
@app.route("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


# Home Dashboard
@app.route("/", methods=["GET", "POST"])
@login_required
def home():

    user_id = session["user_id"]

    # Add New Job Application
    if request.method == "POST":

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            company = request.form["company"]
            role = request.form["role"]
            location = request.form.get("location", "")
            salary = request.form.get("salary", "")
            applied_date = request.form.get("applied_date") or None
            interview_date = request.form.get("interview_date") or None
            source = request.form.get("source", "")
            status = request.form["status"]

            query = """
                INSERT INTO job_applications
                (company, role, location, salary,
                 applied_date, interview_date, source, status, user_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """

            values = (
                company, role, location, salary,
                applied_date, interview_date, source, status, user_id
            )

            cursor.execute(query, values)
            connection.commit()

            print("Job Application Saved Successfully!")

        except mysql.connector.Error as error:
            print("Database Error:", error)

        finally:
            if cursor:
                cursor.close()
            if connection and connection.is_connected():
                connection.close()

        return redirect("/")

    # Dashboard Variables
    connection = None
    cursor = None

    applications = []
    upcoming_interviews = []
    total_applications = 0

    monthly_labels = []
    monthly_counts = []

    stats = {
        "Applied": 0,
        "Interview": 0,
        "Selected": 0,
        "Rejected": 0,
        "On Hold": 0
    }

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # 1. Get User Applications
        cursor.execute("""
            SELECT *
            FROM job_applications
            WHERE user_id = %s
            ORDER BY id DESC
        """, (user_id,))

        applications = cursor.fetchall()

        # 2. Upcoming Interviews
        cursor.execute("""
            SELECT id, company, role, interview_date
            FROM job_applications
            WHERE user_id = %s
            AND interview_date >= CURDATE()
            ORDER BY interview_date ASC
        """, (user_id,))

        upcoming_interviews = cursor.fetchall()

        # 3. Total Applications
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM job_applications
            WHERE user_id = %s
        """, (user_id,))

        total_applications = cursor.fetchone()["total"]

        # 4. Application Status Counts
        cursor.execute("""
            SELECT status, COUNT(*) AS count
            FROM job_applications
            WHERE user_id = %s
            GROUP BY status
        """, (user_id,))

        status_counts = cursor.fetchall()

        for item in status_counts:
            if item["status"] in stats:
                stats[item["status"]] = item["count"]

        # 5. Monthly Job Applications
        cursor.execute("""
            SELECT
                YEAR(applied_date) AS app_year,
                MONTH(applied_date) AS app_month,
                DATE_FORMAT(MIN(applied_date), '%b %Y') AS month_label,
                COUNT(*) AS total_count
            FROM job_applications
            WHERE user_id = %s
            AND applied_date IS NOT NULL
            GROUP BY YEAR(applied_date), MONTH(applied_date)
            ORDER BY YEAR(applied_date), MONTH(applied_date)
        """, (user_id,))

        monthly_data = cursor.fetchall()

        for item in monthly_data:
            monthly_labels.append(item["month_label"])
            monthly_counts.append(int(item["total_count"]))

        print("Total Applications:", total_applications)
        print("Monthly Labels:", monthly_labels)
        print("Monthly Counts:", monthly_counts)

    except mysql.connector.Error as error:
        print("Database Error:", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

    return render_template(
        "index.html",
        applications=applications,
        upcoming_interviews=upcoming_interviews,
        total_applications=total_applications,
        stats=stats,
                monthly_labels=monthly_labels,
        monthly_counts=monthly_counts,
        user_name=session["user_name"]
    
    )


# Delete Job Application
@app.route("/delete/<int:job_id>", methods=["POST"])
@login_required
def delete_application(job_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            DELETE FROM job_applications
            WHERE id = %s AND user_id = %s
        """, (job_id, session["user_id"]))

        connection.commit()

        print("Job Application Deleted Successfully!")

    except mysql.connector.Error as error:
        print("Database Error:", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

    return redirect("/")


# Edit Job Application
@app.route("/edit/<int:job_id>", methods=["GET", "POST"])
@login_required
def edit_application(job_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":

            company = request.form["company"]
            role = request.form["role"]
            location = request.form.get("location", "")
            salary = request.form.get("salary", "")
            applied_date = request.form.get("applied_date") or None
            interview_date = request.form.get("interview_date") or None
            source = request.form.get("source", "")
            status = request.form["status"]

            query = """
                UPDATE job_applications
                SET company = %s,
                    role = %s,
                    location = %s,
                    salary = %s,
                    applied_date = %s,
                    interview_date = %s,
                    source = %s,
                    status = %s
                WHERE id = %s AND user_id = %s
            """

            values = (
                company, role, location, salary,
                applied_date, interview_date, source, status,
                job_id, session["user_id"]
            )

            cursor.execute(query, values)
            connection.commit()

            print("Job Application Updated Successfully!")

            return redirect("/")

        cursor.execute("""
            SELECT *
            FROM job_applications
            WHERE id = %s AND user_id = %s
        """, (job_id, session["user_id"]))

        job = cursor.fetchone()

        if not job:
            return redirect("/")

        return render_template("edit.html", job=job)

    except mysql.connector.Error as error:
        print("Database Error:", error)
        return redirect("/")

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# Export Job Applications to CSV
@app.route("/export")
@login_required
def export_applications():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                id, company, role, location, salary,
                applied_date, interview_date, source, status
            FROM job_applications
            WHERE user_id = %s
            ORDER BY id DESC
        """, (session["user_id"],))

        applications = cursor.fetchall()

        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow([
            "ID", "Company", "Job Role", "Location", "Salary",
            "Applied Date", "Interview Date", "Source", "Status"
        ])

        for job in applications:
            writer.writerow([
                job["id"], job["company"], job["role"],
                job["location"], job["salary"],
                job["applied_date"], job["interview_date"],
                job["source"], job["status"]
            ])

        return Response(
            "\ufeff" + output.getvalue(),
            mimetype="text/csv",
            headers={
                "Content-Disposition":
                "attachment; filename=job_applications.csv"
            }
        )

    except mysql.connector.Error as error:
        print("Database Error:", error)
        return "Unable to export applications", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# Run Flask Application
if __name__ == "__main__":
    app.run(debug=True)