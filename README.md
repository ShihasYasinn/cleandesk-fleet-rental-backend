# Multi-Branch B2B Fleet and Rental Operations Portal - Backend

Django REST Framework and Django Channels (ASGI/Daphne) backend for managing multi-branch vehicle fleets, atomic multi-day reservations, tiered coordinator incentives, simulated Razorpay payments, role-based analytics dashboards, and real-time WebSocket availability sync.

---

## Tech Stack

- **Framework:** Django 6.1, Django REST Framework 3.18
- **Authentication:** JWT (`djangorestframework-simplejwt`) with custom claims (`role`, `branch_name`, `is_superuser`) and refresh token blacklisting
- **Real-Time:** Django Channels 4 + Daphne ASGI (`channels-redis` when `REDIS_URL` is configured, `InMemoryChannelLayer` fallback for local development without Redis)
- **Database:** PostgreSQL (`psycopg2-binary` + `dj-database-url`)
- **Testing:** `pytest` + `pytest-django`
- **Containerization:** Docker and Docker Compose (PostgreSQL 16, Redis 7, Backend ASGI, Frontend)

---

## Project Structure

```text
cleandesk-fleet-rental-backend/
|-- .env.example
|-- .gitignore
|-- Dockerfile
|-- docker-compose.yml
|-- pytest.ini
|-- requirements.txt
|-- README.md
`-- src/
    |-- manage.py
    |-- config/              # settings.py, urls.py, asgi.py (ProtocolTypeRouter), wsgi.py
    |-- commons/             # ApiResponse, pagination, permissions, AppException handler, utils, seed_data
    |-- authentications/     # JWT register, login, logout (token blacklist)
    |-- users/               # Custom email-based User model and superadmin CRUD
    |-- vehicles/            # Vehicle inventory model, branch-scoped Manager CRUD, Coordinator filters
    |-- bookings/            # Booking model, atomic overlap check, MockRazorpayGateway, Channels consumer
    |-- analytics/           # Role-based dashboards (Superadmin, Branch Manager, Booking Coordinator)
    `-- tests/               # Pytest fixtures and test suite
```

---

## Local Project Setup

### Prerequisites
- Python 3.12+
- PostgreSQL 14+ (running locally)
- Redis 7+ (optional for local development; see step 4 below)

### 1. Clone the Repository
```bash
git clone <repository-url>
cd cleandesk-fleet-rental-backend
```

### 2. Create and Activate a Virtual Environment
Windows (PowerShell):
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

Linux / macOS:
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Create the PostgreSQL Database
Create a database in PostgreSQL (for example, `fleet_management`):
```sql
CREATE DATABASE fleet_management;
```

### 5. Configure Environment Variables
Copy `.env.example` to `.env` at the project root:

Windows (PowerShell):
```powershell
Copy-Item .env.example .env
```

Linux / macOS:
```bash
cp .env.example .env
```

Update `.env` with your local values:
```env
SECRET_KEY=replace-with-a-secure-random-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

DATABASE_URL=postgresql://postgres:your_postgres_password@localhost:5432/fleet_management

# Leave REDIS_URL empty if Redis is not running locally (uses InMemoryChannelLayer)
REDIS_URL=

CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000
ACCESS_TOKEN_LIFETIME_MINUTES=1440
REFRESH_TOKEN_LIFETIME_DAYS=7
```

Note: If you have Redis running locally on port `6379`, set `REDIS_URL=redis://127.0.0.1:6379/0`.

### 6. Apply Database Migrations
```bash
cd src
python manage.py migrate
```

### 7. Seed Sample Data (Recommended)
Run the idempotent seed command to create sample branches, Superadmin/Manager/Coordinator accounts, vehicles, and bookings:
```bash
python manage.py seed_data
```
To clear non-superuser data and re-seed from scratch:
```bash
python manage.py seed_data --reset
```

Optional manual superuser creation:
```bash
python manage.py createsuperuser
```

### 8. Start the Development Server (HTTP + WebSockets)
`daphne` is configured at the top of `INSTALLED_APPS`, so `runserver` serves both REST HTTP and WebSocket connections on port `8000`:
```bash
python manage.py runserver
```
Alternative direct ASGI command (from `src/`):
```bash
daphne -b 0.0.0.0 -p 8000 config.asgi:application
```

- REST API Base URL: `http://localhost:8000`
- WebSocket Endpoint: `ws://localhost:8000/ws/availability/`
- Django Admin: `http://localhost:8000/admin/`

---

## Docker Setup

Make sure the frontend repository is located at `../cleandesk-fleet-rental-frontend` (or update `services.frontend.build.context` in `docker-compose.yml`), then run:

```bash
docker compose up --build
```

Services started:
- `db` - PostgreSQL 16 on port `5432`
- `redis` - Redis 7 on port `6379`
- `backend` - Daphne ASGI server (automatically runs `migrate`, `seed_data`, and starts on `http://localhost:8000`)
- `frontend` - Frontend application on `http://localhost:5173`

To run only the backend stack (`db`, `redis`, `backend`) without the frontend container:
```bash
docker compose up --build db redis backend
```

---

## Seeded Demo Accounts

| Role | Branch | Email | Password |
| :--- | :--- | :--- | :--- |
| Superadmin | HQ | `superadmin@cleandesk.com` | `Admin@123` |
| Branch Manager | Mumbai | `manager.mumbai@cleandesk.com` | `Password@123` |
| Branch Manager | Bengaluru | `manager.bengaluru@cleandesk.com` | `Password@123` |
| Branch Manager | Delhi | `manager.delhi@cleandesk.com` | `Password@123` |
| Booking Coordinator | Mumbai | `coord.mumbai@cleandesk.com` | `Password@123` |
| Booking Coordinator | Bengaluru | `coord.bengaluru@cleandesk.com` | `Password@123` |
| Booking Coordinator | Delhi | `coord.delhi@cleandesk.com` | `Password@123` |

---

## API Overview and Response Contract

### Standard Response Envelope
Success:
```json
{
  "status": true,
  "message": "Request successful.",
  "data": {}
}
```

Paginated List (`pagination` always appears at the bottom):
```json
{
  "status": true,
  "message": "Data retrieved successfully.",
  "data": [],
  "pagination": {
    "total_items": 12,
    "total_pages": 2,
    "current_page": 1,
    "page_size": 10,
    "has_next": true,
    "has_previous": false,
    "next": "http://localhost:8000/vehicles/?page=2",
    "previous": null
  }
}
```

Structured Error Envelope (unhandled 500s and raw tracebacks are never exposed):
```json
{
  "status": false,
  "message": "The selected vehicle is unavailable for the requested dates.",
  "data": null,
  "error_code": "VEHICLE_UNAVAILABLE_FOR_DATES"
}
```
Implemented domain error codes:
- `VEHICLE_UNAVAILABLE_FOR_DATES` (`409`)
- `INVALID_DATE_RANGE` (`400`)
- `DUPLICATE_REGISTRATION` (`409`)
- `UNAUTHORIZED_ROLE` (`403`)
- `INVALID_STATUS_TRANSITION` (`400`)

### Endpoints Summary

| Module | Method and Path | Access | Description |
| :--- | :--- | :--- | :--- |
| Auth | `POST /auth/register/` | Public | Register Manager or Coordinator and issue JWT tokens |
| Auth | `POST /auth/login/` | Public | Authenticate with email and password |
| Auth | `POST /auth/logout/` | Authenticated | Blacklist submitted refresh token |
| Users | `GET, POST /users/` | Superadmin | List (paginated/filtered) and create users |
| Users | `GET, PUT, PATCH, DELETE /users/<id>/` | Superadmin | View, edit, or delete a user |
| Vehicles | `GET /vehicles/` | Manager (own branch), Coordinator/Superadmin (all) | Paginated fleet list with `branch_name`, `category`, `status`, `search`, `available_from`, `available_to` filters |
| Vehicles | `GET /vehicles/branch/<branch_name>/` | Manager (own branch), Coordinator/Superadmin (all) | Branch-filtered fleet list |
| Vehicles | `POST /vehicles/` | Manager (own branch), Superadmin | Add a vehicle |
| Vehicles | `GET, PUT, PATCH, DELETE /vehicles/<id>/` | Manager (own branch), Coordinator (read-only), Superadmin | View, update, or delete a vehicle |
| Bookings | `GET /bookings/` | Manager (own branch), Coordinator/Superadmin (all) | Paginated bookings filtered by `status`, `branch_name`, `vehicle_id`, date range, or `mine=true` |
| Bookings | `GET /bookings/my-bookings/` | Coordinator | Paginated bookings created by the logged-in coordinator |
| Bookings | `POST /bookings/` | Coordinator | Atomic reservation with overlap validation and tiered incentive calculation |
| Bookings | `GET /bookings/<id>/` | Manager (own branch), Coordinator/Superadmin | View booking detail |
| Bookings | `PATCH /bookings/<id>/status/` | Manager (own branch), Superadmin | Confirm, cancel, or complete a booking + WebSocket broadcast |
| Bookings | `POST /bookings/<id>/pay/` | Authenticated (Manager scoped to own branch) | Simulated Razorpay payment capture and auto-confirmation + WebSocket broadcast |
| Analytics | `GET /analytics/superadmin-dashboard/` | Superadmin | Cross-branch users, fleet, bookings, financials, branch breakdown, and leaderboard |
| Analytics | `GET /analytics/branch-summary/` | Manager (own branch), Superadmin | Branch KPIs, revenue, active bookings, fleet utilization %, and coordinator leaderboard |
| Analytics | `GET /analytics/manager-dashboard/` | Manager (own branch), Superadmin | Alias to `/analytics/branch-summary/` |
| Analytics | `GET /analytics/coordinator-dashboard/` | Coordinator | Personal booking KPIs, earned/pending incentives, and live branch fleet counts |
| WebSocket | `WS /ws/availability/` | Server-push stream | Real-time booking and availability release broadcasts |

---

## Overlap-Check Query Logic and Incentive Tiers

Bookings use inclusive calendar dates (`[start_date, end_date]`):
```text
rental_days = (end_date - start_date).days + 1
```

Two date ranges `[start_a, end_a]` and `[start_b, end_b]` overlap if and only if:
```text
existing.start_date <= requested_end  AND  existing.end_date >= requested_start
```

Only active blocking statuses (`PENDING`, `CONFIRMED`) lock vehicle dates. `CANCELLED` and `COMPLETED` bookings do not block availability.

Inside `BookingService.create_booking` (`POST /bookings/`):
1. Open `transaction.atomic()`.
2. Lock the target vehicle row using `Vehicle.objects.select_for_update().filter(pk=vehicle_id)` to serialize concurrent requests.
3. Verify `vehicle.status == "AVAILABLE"`.
4. Query overlapping bookings via `find_overlapping_bookings`:
   ```python
   Booking.objects.filter(
       vehicle_id=vehicle_id,
       status__in=("PENDING", "CONFIRMED"),
       start_date__lte=end_date,
       end_date__gte=start_date,
   )
   ```
   If any row exists, raise `AppException("VEHICLE_UNAVAILABLE_FOR_DATES")`.
5. Compute `total_amount = rental_days * daily_rate` and tiered `coordinator_incentive`:
   - `5%` for bookings under `10,000.00`
   - `8%` for bookings `10,000.00` and above
6. Schedule the WebSocket broadcast with `transaction.on_commit(...)` so events fire only after PostgreSQL commits.

The same overlap predicate powers `GET /vehicles/?available_from=YYYY-MM-DD&available_to=YYYY-MM-DD`.

---

## WebSocket and Frontend State Architecture

### Backend WebSocket Flow
- Endpoint: `ws://localhost:8000/ws/availability/` (`AvailabilityConsumer` in `src/bookings/consumers.py`, routed through `ProtocolTypeRouter` in `src/config/asgi.py`).
- Clients join the `availability_updates` channel group on connect.
- When `POST /bookings/`, `PATCH /bookings/<id>/status/`, or `POST /bookings/<id>/pay/` commits, `broadcast_booking_update` sends:
  ```json
  {
    "event_type": "booking_created | booking_confirmed | booking_cancelled | booking_completed | payment_captured",
    "booking_id": 10,
    "vehicle_id": 1,
    "registration_number": "MH01AB1234",
    "model_name": "Toyota Innova Crysta",
    "branch_name": "Mumbai",
    "vehicle_status": "AVAILABLE",
    "booking_status": "CANCELLED",
    "availability_released": true,
    "start_date": "2026-12-10",
    "end_date": "2026-12-12",
    "total_amount": "10500.00",
    "coordinator_incentive": "840.00",
    "message": "Booking #10 cancelled. MH01AB1234 availability released."
  }
  ```

### Frontend State Architecture
- **Auth Store:** Stores JWT `access`, `refresh`, and `user` (`id`, `role`, `branch_name`, `is_superuser`), attaches `Authorization: Bearer <access>` on requests, and redirects to `/login` on `401`.
- **App-Shell WebSocket Provider:** Opens a single connection to `/ws/availability/` while authenticated, exposes connection status (`connected` / `reconnecting`), displays toast notifications from `event.message`, and re-fetches active Fleet Explorer, Bookings, and Dashboard queries in real time without full page reloads.

---

## Running Tests (Pytest)

Run against the configured PostgreSQL database from the repository root:
```powershell
pytest
```

Run using an isolated in-memory SQLite database (no external PostgreSQL required):
```powershell
$env:USE_SQLITE_TESTS='1'
pytest --no-migrations
```

Test coverage in `src/tests/test_fleet_bookings.py`:
1. `test_overlapping_date_range_double_booking_prevented` - partial, boundary, and exact overlap rejection (`VEHICLE_UNAVAILABLE_FOR_DATES`) plus adjacent non-overlapping success
2. `test_tiered_coordinator_incentive_calculation` - `5%` under `10,000` and `8%` at `10,000+`
3. `test_rbac_enforcement_for_coordinator_and_manager` - `UNAUTHORIZED_ROLE` enforcement across Coordinator and Manager boundaries
4. `test_booking_cancellation_releases_availability` - verifying cancelled bookings restore availability in `GET /vehicles/` and allow rebooking
5. `test_register_payment_simulation_and_branch_analytics` - end-to-end `/auth/register/`, `/bookings/<id>/pay/`, and `/analytics/branch-summary/`
6. `test_seed_data_command_is_idempotent` - verifying `seed_data` populates expected records without duplicating on re-run
