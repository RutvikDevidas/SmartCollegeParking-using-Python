import mysql.connector

from database import get_connection


AREAS = ("A", "B")
PATHS_PER_AREA = (1, 2, 3)
SPACES_PER_PATH = 10


def build_slot_assignments(active_bookings):
    preferred_lot_types = {}
    for area in AREAS:
        for path_number in PATHS_PER_AREA:
            preferred_lot_types[(area, f"P{path_number}")] = (
                "Four Wheeler" if path_number == 3 else "Two Wheeler"
            )

    target_lot_counts = {
        vehicle_type: sum(
            lot_type == vehicle_type for lot_type in preferred_lot_types.values()
        )
        for vehicle_type in ("Two Wheeler", "Four Wheeler")
    }
    active_lot_types = {}

    for slot_number, vehicle_type in active_bookings:
        area, path, _ = slot_number.split("-", 2)
        lot = (area, path)
        if lot not in preferred_lot_types:
            raise ValueError(
                f"Active booking uses an unconfigured parking space: {slot_number}"
            )
        if vehicle_type not in target_lot_counts:
            raise ValueError(
                f"Active booking has an unsupported vehicle type: {vehicle_type}"
            )
        if lot in active_lot_types and active_lot_types[lot] != vehicle_type:
            raise ValueError(
                f"Conflicting active bookings use path {area}-{path}"
            )
        active_lot_types[lot] = vehicle_type

    four_wheeler_lot_count = target_lot_counts["Four Wheeler"]
    two_wheeler_lot_count = len(preferred_lot_types) - four_wheeler_lot_count
    active_four_wheeler_lots = {
        lot for lot, kind in active_lot_types.items() if kind == "Four Wheeler"
    }
    active_two_wheeler_lots = {
        lot for lot, kind in active_lot_types.items() if kind == "Two Wheeler"
    }
    if (
        len(active_four_wheeler_lots) > four_wheeler_lot_count
        or len(active_two_wheeler_lots) > two_wheeler_lot_count
    ):
        raise ValueError(
            "Active bookings exceed the configured capacity for a vehicle type."
        )

    four_wheeler_lots = set(active_four_wheeler_lots)
    preferred_four_wheeler_lots = [
        lot for lot, kind in sorted(preferred_lot_types.items())
        if kind == "Four Wheeler"
    ]
    for lot in preferred_four_wheeler_lots + sorted(preferred_lot_types):
        if len(four_wheeler_lots) >= four_wheeler_lot_count:
            break
        if lot not in active_two_wheeler_lots:
            four_wheeler_lots.add(lot)

    if len(four_wheeler_lots) != four_wheeler_lot_count:
        raise ValueError("Unable to balance parking paths around active bookings.")

    assignments = {}
    for area in AREAS:
        for path_number in PATHS_PER_AREA:
            lot = (area, f"P{path_number}")
            vehicle_type = (
                "Four Wheeler" if lot in four_wheeler_lots else "Two Wheeler"
            )
            for space_number in range(1, SPACES_PER_PATH + 1):
                slot_number = f"{area}-P{path_number}-{space_number:02d}"
                assignments[slot_number] = vehicle_type

    return assignments


def seed_parking_slots():
    connection = get_connection()
    cursor = connection.cursor()
    created = 0

    try:
        cursor.execute("SET SESSION lock_wait_timeout = 5")

        cursor.execute("SHOW COLUMNS FROM parking_slots LIKE 'vehicle_type'")
        slot_vehicle_column = cursor.fetchone()
        if slot_vehicle_column and "'Any'" not in slot_vehicle_column[1]:
            cursor.execute("""
                ALTER TABLE parking_slots
                MODIFY vehicle_type ENUM('Two Wheeler', 'Four Wheeler', 'Any')
                NOT NULL DEFAULT 'Any'
            """)

        cursor.execute("SHOW COLUMNS FROM bookings")
        booking_columns = {column[0] for column in cursor.fetchall()}
        if "vehicle_type" not in booking_columns:
            cursor.execute("""
                ALTER TABLE bookings
                ADD COLUMN vehicle_type
                    ENUM('Two Wheeler', 'Four Wheeler')
                    NOT NULL DEFAULT 'Two Wheeler'
            """)
        if "vehicle_registration" not in booking_columns:
            cursor.execute("""
                ALTER TABLE bookings
                ADD COLUMN vehicle_registration
                    VARCHAR(24) NOT NULL DEFAULT ''
            """)

        cursor.execute("""
            SELECT parking_slots.slot_number, bookings.vehicle_type
            FROM bookings
            JOIN parking_slots ON parking_slots.id=bookings.slot_id
            WHERE bookings.status='Booked'
              AND bookings.booking_date >= CURDATE()
        """)
        assignments = build_slot_assignments(cursor.fetchall())

        for area in AREAS:
            for path_number in PATHS_PER_AREA:
                for space_number in range(1, SPACES_PER_PATH + 1):
                    slot_number = f"{area}-P{path_number}-{space_number:02d}"
                    vehicle_type = assignments[slot_number]
                    cursor.execute(
                        """
                        INSERT IGNORE INTO parking_slots
                            (slot_number, vehicle_type, status)
                        VALUES (%s, %s, 'Available')
                        """,
                        (slot_number, vehicle_type),
                    )
                    created += cursor.rowcount
                    cursor.execute(
                        """
                        UPDATE parking_slots
                        SET vehicle_type=%s
                        WHERE slot_number=%s
                        """,
                        (vehicle_type, slot_number),
                    )

        connection.commit()
        return created
    except mysql.connector.Error:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    print(f"Added {seed_parking_slots()} campus parking spaces.")
