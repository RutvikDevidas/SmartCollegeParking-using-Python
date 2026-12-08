# SmartPark

SmartPark is a college parking web application for students to find and reserve campus parking spaces.

## Features

- Student registration and sign-in
- Parking spaces organized by area and path for two-wheelers and four-wheelers
- Booking with vehicle type and registration details
- Dashboard to view, move, or cancel an active booking
- Automatic release of expired bookings
- Seed script for the campus parking layout

## Technology

- Python with Flask
- MySQL
- HTML templates with Tailwind CSS

## Requirements

- Python 3.9 or later
- MySQL Server
- Node.js and npm (to build the Tailwind stylesheet)

## Setup

Clone the repository and enter its directory:

```shell
git clone https://github.com/RutvikDevidas/SmartCollegeParking-using-Python.git
cd SmartCollegeParking-using-Python
```

Create and activate a virtual environment:

```shell
python -m venv .venv
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```shell
source .venv/bin/activate
```

Install the Python and Node dependencies:

```shell
pip install -r requirements.txt
npm install
```

Create the database tables using the provided schema:

```shell
mysql -u root -p < schema.sql
```

Configure the MySQL connection with environment variables. The defaults are `localhost` for the host, `root` for the user, an empty password, and `college` for the database.

Windows PowerShell:

```powershell
$env:MYSQL_HOST = "localhost"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = "your-mysql-password"
$env:MYSQL_DATABASE = "college"
$env:SECRET_KEY = "replace-with-a-long-random-secret"
```

macOS or Linux:

```shell
export MYSQL_HOST=localhost
export MYSQL_USER=root
export MYSQL_PASSWORD=your-mysql-password
export MYSQL_DATABASE=college
export SECRET_KEY=replace-with-a-long-random-secret
```

Build the stylesheet and initialize parking spaces:

```shell
npx @tailwindcss/cli -i static/css/input.css -o static/css/output.css
python seed_parking_slots.py
```

Run the application:

```shell
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser. The Flask development server is intended for local development, not production deployment.
