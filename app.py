from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
from werkzeug.security import check_password_hash
from database import get_connection
from functools import wraps
from datetime import date
import os

import mysql.connector

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-development-key")
_last_daily_refresh = None


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def refresh_expired_bookings():
    global _last_daily_refresh

    today = date.today()
    if _last_daily_refresh == today:
        return

    con = get_connection()
    cursor = con.cursor()

    try:
        con.start_transaction()
        cursor.execute(
            """
            SELECT id, slot_id FROM bookings
            WHERE status='Booked' AND booking_date < %s
            ORDER BY id
            FOR UPDATE
            """,
            (today,),
        )
        expired_bookings = cursor.fetchall()

        if expired_bookings:
            booking_ids = [booking[0] for booking in expired_bookings]
            slot_ids = sorted({booking[1] for booking in expired_bookings})
            booking_placeholders = ", ".join(["%s"] * len(booking_ids))
            slot_placeholders = ", ".join(["%s"] * len(slot_ids))

            cursor.execute(
                f"""
                DELETE FROM bookings
                WHERE id IN ({booking_placeholders}) AND status='Booked'
                """,
                tuple(booking_ids),
            )
            cursor.execute(
                f"""
                UPDATE parking_slots
                SET status='Available'
                WHERE id IN ({slot_placeholders})
                  AND NOT EXISTS (
                      SELECT 1 FROM bookings
                      WHERE bookings.slot_id=parking_slots.id
                        AND bookings.status='Booked'
                  )
                """,
                tuple(slot_ids),
            )

        cursor.execute("DELETE FROM bookings WHERE status='Cancelled'")
        con.commit()
    except mysql.connector.Error:
        con.rollback()
        app.logger.exception("Database error while refreshing daily bookings.")
        raise
    finally:
        cursor.close()
        con.close()

    _last_daily_refresh = today


def group_slots_by_lot(slots):
    lots = {}
    for slot in slots:
        area, path, _ = slot["slot_number"].split("-", 2)
        lots.setdefault((area, path), []).append(slot)

    return [
        {"area": area, "path": path, "slots": lot_slots}
        for (area, path), lot_slots in sorted(lots.items())
    ]


@app.route("/")
def index():
    return render_template("index.html")


# REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("register"))

        con = get_connection()
        cursor = con.cursor()

        try:
            cursor.execute(
                """INSERT INTO users (name, email, password, role)
                   VALUES (%s, %s, %s, 'student')""",
                (name, email, password)
            )
            con.commit()
            flash("Registration successful. Please login.")

        except mysql.connector.IntegrityError:
            flash("Email already registered.")

        finally:
            cursor.close()
            con.close()

        return redirect(url_for("login"))

    return render_template("register.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        con = get_connection()
        cursor = con.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT * FROM users WHERE email=%s",
                (email,)
            )

            user = cursor.fetchone()
            if user:
                stored_password = user["password"]
                password_matches = stored_password == password
                if (
                    not password_matches
                    and stored_password.startswith(("scrypt:", "pbkdf2:"))
                ):
                    password_matches = check_password_hash(stored_password, password)

                if password_matches:
                    if stored_password != password:
                        cursor.execute(
                            "UPDATE users SET password=%s WHERE id=%s",
                            (password, user["id"]),
                        )
                        con.commit()

                    session.clear()
                    session["user_id"] = user["id"]
                    session["name"] = user["name"]
                    return redirect(url_for("dashboard"))
        finally:
            cursor.close()
            con.close()

        flash("Invalid email or password.")

    return render_template("login.html")


# DASHBOARD
@app.route("/dashboard")
@login_required
def dashboard():
    refresh_expired_bookings()

    con = get_connection()
    con.autocommit = True
    cursor = con.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT * FROM parking_slots
            ORDER BY slot_number
        """)
        slots = cursor.fetchall()
        two_wheeler_slots = [
            slot for slot in slots
            if slot["vehicle_type"] == "Two Wheeler"
        ]
        four_wheeler_slots = [
            slot for slot in slots
            if slot["vehicle_type"] == "Four Wheeler"
        ]
        two_wheeler_lots = group_slots_by_lot(two_wheeler_slots)
        four_wheeler_lots = group_slots_by_lot(four_wheeler_slots)

        cursor.execute("""
            SELECT b.id, b.slot_id, p.slot_number, p.vehicle_type,
                   b.booking_date, b.status, b.vehicle_type AS booked_vehicle_type,
                   b.vehicle_registration
            FROM bookings b
            JOIN parking_slots p ON b.slot_id = p.id
            WHERE b.user_id=%s
            ORDER BY b.id DESC
        """, (session["user_id"],))

        bookings = cursor.fetchall()
        available_count = sum(
            slot["status"] == "Available" for slot in slots
        )
        active_booking_count = sum(
            booking["status"] == "Booked" for booking in bookings
        )
        active_booking = next(
            (booking for booking in bookings if booking["status"] == "Booked"),
            None,
        )
        available_move_slots = {
            booking["id"]: [
                slot for slot in slots
                if slot["status"] == "Available"
                and slot["id"] != booking["slot_id"]
                and slot["vehicle_type"] == booking["booked_vehicle_type"]
            ]
            for booking in bookings
            if booking["status"] == "Booked"
        }

        cursor.execute("""
            SELECT COUNT(*) AS active_reservations
            FROM bookings
            WHERE status='Booked'
        """)
        all_active_reservations = cursor.fetchone()["active_reservations"]
    finally:
        cursor.close()
        con.close()

    return render_template(
        "dashboard.html",
        slots=slots,
        two_wheeler_lots=two_wheeler_lots,
        four_wheeler_lots=four_wheeler_lots,
        bookings=bookings,
        available_count=available_count,
        two_wheeler_available_count=sum(
            slot["status"] == "Available" for slot in two_wheeler_slots
        ),
        four_wheeler_available_count=sum(
            slot["status"] == "Available" for slot in four_wheeler_slots
        ),
        active_booking_count=active_booking_count,
        active_booking=active_booking,
        all_active_reservations=all_active_reservations,
        available_move_slots=available_move_slots,
    )


# BOOK PARKING SLOT - STUDENT
@app.route("/book/<int:slot_id>", methods=["GET", "POST"])
@login_required
def book_slot(slot_id):
    refresh_expired_bookings()

    if request.method == "GET":
        con = get_connection()
        cursor = con.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT id, slot_number, vehicle_type, status
                FROM parking_slots
                WHERE id=%s
            """, (slot_id,))
            slot = cursor.fetchone()
            cursor.execute("""
                SELECT id FROM bookings
                WHERE user_id=%s AND status='Booked'
                LIMIT 1
            """, (session["user_id"],))
            has_active_booking = cursor.fetchone() is not None
        finally:
            cursor.close()
            con.close()

        if not slot or slot["status"] != "Available":
            flash("That parking space is no longer available.")
            return redirect(url_for("dashboard"))
        if slot["vehicle_type"] not in {"Two Wheeler", "Four Wheeler"}:
            flash("That parking space has not been assigned a vehicle type.")
            return redirect(url_for("dashboard"))
        if has_active_booking:
            flash("You already have an active booking. Move it from your dashboard.")
            return redirect(url_for("dashboard"))

        return render_template("booking.html", slot=slot)

    vehicle_type = request.form.get("vehicle_type", "").strip()
    vehicle_registration = request.form.get("vehicle_registration", "").strip().upper()
    if vehicle_type not in {"Two Wheeler", "Four Wheeler"}:
        flash("Choose your vehicle type.")
        return redirect(url_for("book_slot", slot_id=slot_id))
    if not 2 <= len(vehicle_registration) <= 24:
        flash("Enter a valid vehicle registration number (2–24 characters).")
        return redirect(url_for("book_slot", slot_id=slot_id))

    con = get_connection()
    cursor = con.cursor()

    try:
        con.start_transaction()

        cursor.execute("""
            SELECT status, vehicle_type FROM parking_slots
            WHERE id=%s FOR UPDATE
        """, (slot_id,))

        slot = cursor.fetchone()

        if not slot or slot[0] != "Available":
            con.rollback()
            flash("Sorry! This parking slot is not available.")
            return redirect(url_for("dashboard"))
        if slot[1] != vehicle_type:
            con.rollback()
            flash("That parking space is reserved for a different vehicle type.")
            return redirect(url_for("dashboard"))

        cursor.execute(
            "SELECT id FROM users WHERE id=%s FOR UPDATE",
            (session["user_id"],),
        )
        if not cursor.fetchone():
            con.rollback()
            flash("Your student account could not be found.")
            return redirect(url_for("login"))

        cursor.execute("""
            SELECT id FROM bookings
            WHERE user_id=%s AND status='Booked'
            LIMIT 1
            FOR UPDATE
        """, (session["user_id"],))
        if cursor.fetchone():
            con.rollback()
            flash("You already have an active booking. Move it from your dashboard instead.")
            return redirect(url_for("dashboard"))

        cursor.execute("""
            INSERT INTO bookings
            (user_id, slot_id, booking_date, vehicle_type,
             vehicle_registration, status)
            VALUES (%s, %s, CURDATE(), %s, %s, 'Booked')
        """, (
            session["user_id"],
            slot_id,
            vehicle_type,
            vehicle_registration,
        ))

        cursor.execute("""
            UPDATE parking_slots
            SET status='Occupied'
            WHERE id=%s
        """, (slot_id,))

        con.commit()
        flash("Parking slot booked successfully!")

    except mysql.connector.Error:
        con.rollback()
        app.logger.exception("Database error while creating a student booking.")
        flash("Unable to complete booking.")

    finally:
        cursor.close()
        con.close()

    return redirect(url_for("dashboard"))


# UPDATE BOOKING - STUDENT
@app.route("/bookings/<int:booking_id>/update", methods=["POST"])
@login_required
def update_booking(booking_id):
    refresh_expired_bookings()

    target_slot_id = request.form.get("slot_id", type=int)
    if not target_slot_id:
        flash("Choose an available parking space.")
        return redirect(url_for("dashboard"))

    con = get_connection()
    cursor = con.cursor(dictionary=True)

    try:
        con.start_transaction()

        cursor.execute("""
            SELECT slot_id, vehicle_type FROM bookings
            WHERE id=%s AND user_id=%s AND status='Booked'
            FOR UPDATE
        """, (booking_id, session["user_id"]))

        booking = cursor.fetchone()
        if not booking:
            con.rollback()
            flash("Active booking not found.")
            return redirect(url_for("dashboard"))

        current_slot_id = booking["slot_id"]
        if current_slot_id == target_slot_id:
            con.rollback()
            flash("Your booking already uses that parking space.")
            return redirect(url_for("dashboard"))

        locked_slot_ids = sorted((current_slot_id, target_slot_id))
        placeholders = ", ".join(["%s"] * len(locked_slot_ids))
        cursor.execute(
            f"""
            SELECT id, status, vehicle_type FROM parking_slots
            WHERE id IN ({placeholders})
            ORDER BY id
            FOR UPDATE
            """,
            tuple(locked_slot_ids),
        )
        slots = {slot["id"]: slot for slot in cursor.fetchall()}

        target_slot = slots.get(target_slot_id)
        if not target_slot or target_slot["status"] != "Available":
            con.rollback()
            flash("That parking space is no longer available.")
            return redirect(url_for("dashboard"))
        if target_slot["vehicle_type"] != booking["vehicle_type"]:
            con.rollback()
            flash("Choose an available space for your booked vehicle type.")
            return redirect(url_for("dashboard"))

        cursor.execute(
            "UPDATE parking_slots SET status='Available' WHERE id=%s",
            (current_slot_id,),
        )
        cursor.execute(
            "UPDATE parking_slots SET status='Occupied' WHERE id=%s",
            (target_slot_id,),
        )
        cursor.execute(
            """
            UPDATE bookings SET slot_id=%s
            WHERE id=%s AND user_id=%s AND status='Booked'
            """,
            (target_slot_id, booking_id, session["user_id"]),
        )

        con.commit()
        flash("Your booking was moved to the new parking space.")

    except mysql.connector.Error:
        con.rollback()
        app.logger.exception("Database error while updating a student booking.")
        flash("Unable to update your booking.")

    finally:
        cursor.close()
        con.close()

    return redirect(url_for("dashboard"))


# DELETE BOOKING - STUDENT (soft delete to preserve booking history)
@app.route("/cancel/<int:booking_id>", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    refresh_expired_bookings()

    con = get_connection()
    cursor = con.cursor()

    try:
        con.start_transaction()

        cursor.execute("""
            SELECT slot_id FROM bookings
            WHERE id=%s AND user_id=%s
            AND status='Booked'
            FOR UPDATE
        """, (booking_id, session["user_id"]))

        booking = cursor.fetchone()

        if not booking:
            con.rollback()
            flash("Booking not found.")
            return redirect(url_for("dashboard"))

        cursor.execute("""
            SELECT id FROM parking_slots
            WHERE id=%s FOR UPDATE
        """, (booking[0],))
        if not cursor.fetchone():
            con.rollback()
            flash("The parking space for this booking no longer exists.")
            return redirect(url_for("dashboard"))

        cursor.execute("""
            DELETE FROM bookings
            WHERE id=%s AND user_id=%s AND status='Booked'
        """, (booking_id, session["user_id"]))

        cursor.execute("""
            UPDATE parking_slots
            SET status='Available'
            WHERE id=%s
        """, (booking[0],))

        con.commit()
        flash("Booking cancelled successfully.")

    except mysql.connector.Error:
        con.rollback()
        app.logger.exception("Database error while cancelling a student booking.")
        flash("Unable to cancel booking.")

    finally:
        cursor.close()
        con.close()

    return redirect(url_for("dashboard"))


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
    