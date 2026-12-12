# Student Mission 2.0 Coaching Platform

Full-stack coaching website, **Admin Panel**, and **Student Portal** built with **FastAPI**, **SQLite**, and modern **HTML5/CSS3/ES6 JavaScript**.

## Key Features
- **Public Coaching Website (`/`):**
  - Dynamic **Batches & Timings** (`Foundation`, `Entrance`, `Competitive`), filter tabs, and enquiry batch selector.
  - Solo Educator **Bio & Achievements** (`#teacher-bio`) with optional photo upload.
  - Admin-managed **Mentors**, **Track Record**, **Campus & Helpline Details**, and **WhatsApp** quick-contact.
  - Free Demo & Admission Enquiry form.
- **Admin Panel (`/admin`):**
  - **Batches & Timings:** Add, edit, show/hide, or delete batches, timings, modes, and highlights.
  - **Teacher Bio & Campus:** Edit solo educator bio, achievements, photo, campus address, timings, phone, email, and announcement ticker.
  - **Mentors & Track Record:** Add, edit, or delete mentor cards and student result/review cards.
  - **Groups & Students:** Create/edit batch groups and assign students to groups.
  - **Notices & Study Material:** Publish notices and upload study materials to **All Students** or **Specific Groups**.
  - **Timed Quizzes:** Configurable countdown limit, negative marking, interactive MCQ builder, and CSV bulk import.
  - **Paid Mock Tests & Payment Approvals:** Set test price (`₹`), upload per-test **Payment QR Code**, review UTR & payment screenshot proofs, and approve to grant **unlimited retakes**.
- **Student Portal (`/student`):**
  - View group-targeted notices and download protected study materials.
  - Take **Timed Quizzes** with live server-enforced countdown timer & auto-submit.
  - Pay via **Mock Test QR Code**, submit UTR + screenshot, and take **unlimited mock test attempts** once approved by Admin.

## Local Development Setup
1. Install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
2. Start the server:
   ```powershell
   python -m uvicorn app.main:app --reload --port 8000
   ```
3. Open in your browser:
   - Public Website: `http://127.0.0.1:8000/`
   - Student Portal: `http://127.0.0.1:8000/student`
   - Admin Panel: `http://127.0.0.1:8000/admin`

### Local Development Accounts (Disabled Automatically in Production)
- **Admin:** `admin@studentmission.in` / `Admin@123`
- **Demo Student:** `student@studentmission.in` / `Student@123`

## Production Deployment

Copy `.env.example` to `.env` (or configure these variables in your hosting platform):
- `SM_ENV=production` (disables demo login hints, disables demo student seeding, disables `/docs` & `/redoc`)
- `SM_SECRET_KEY=<long-random-string>`
- `SM_ADMIN_EMAIL=<your-admin-email>`
- `SM_ADMIN_PASSWORD=<strong-initial-admin-password>`
- `SM_COOKIE_SECURE=true` (when served over HTTPS)
- `SM_SEED_DEMO_DATA=false`
- `SM_DB_PATH=/data/student_mission.db` and `SM_UPLOAD_DIR=/data/uploads` (mount a persistent disk at `/data`)

### Option 1: Deploy with Docker
```bash
docker build -t student-mission .
docker run -d -p 8000:8000 \
  -v sm_data:/data \
  --env-file .env \
  student-mission
```

### Option 2: Deploy on Render
This repo includes [render.yaml](render.yaml) with a persistent `/data` disk and `/health` check configured out of the box. Connect the GitHub repository in Render as a Blueprint and set `SM_ADMIN_PASSWORD`.

### Option 3: VPS / Bare Metal (Behind Nginx/Caddy HTTPS)
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
```

## Running Automated Tests
```powershell
python -m pytest -v
```
