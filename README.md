# College Event Management System (CampusConnect)

A web application where students browse and register for college events and an administrator manages them.
Built as a Git mini-project with **Python, Flask, SQLite, Jinja2, Bootstrap 5, HTML, CSS and JavaScript**.

## Features
- Student sign-up, login and logout with hashed passwords
- Two roles (admin and student), each blocked from the other's pages
- Create, edit and delete events; status Upcoming / Ongoing / Completed
- Search by name and filter by category
- Register and cancel, with duplicate prevention and seat limits
- Admin statistics and registration management
- Responsive design, form validation, success and error messages

## Run it in VS Code
You need Python 3.9 or newer, Git, and VS Code with the Python extension.

1. Unzip the project, then in VS Code choose **File > Open Folder** and pick `college_event_management`.
2. Open a terminal (**Terminal > New Terminal**).
3. Create and activate a virtual environment.

   Windows:
   ```
   python -m venv venv
   venv\Scripts\activate
   ```
   If PowerShell blocks activation, choose a "Command Prompt" terminal in VS Code instead.

   macOS / Linux:
   ```
   python3 -m venv venv
   source venv/bin/activate
   ```
4. Install the dependencies and start the app:
   ```
   pip install -r requirements.txt
   python app.py
   ```
5. Open http://127.0.0.1:5000. Press `Ctrl+C` to stop.

The database `college_events.db` is created automatically with sample events.
To start fresh, stop the app, delete that file and run again.
While editing code you can use `flask --app app run --debug` for auto-reload.
Bootstrap and the icons are stored in `static/vendor`, so the demo works without internet.

## Demo accounts
| Role | Email | Password |
|---|---|---|
| Admin | admin@college.edu | Admin@123 |
| Student | student@college.edu | Student@123 |

These are for demonstration only. Change them in `database.py` (and recreate the database) before any real use.

## Testing checklist
Use a normal window for the admin and a private/incognito window for the student.

**Student**
1. Register a new account. Try a mismatched password to see the error.
2. Log in, open **All Events**, search "code", then filter by category.
3. Open an event and register. The register button is replaced by "You are registered".
4. Check **My Registrations**, then cancel.
5. Type `/admin` after the address: you get "403 permission denied".

**Administrator**
1. Log in and check the statistics.
2. Add an event with maximum participants = 1.
3. Register for it as one student, then try as another: "This event is full".
4. Edit the event, change its status, and open **Registrations** to add or remove students.
5. Delete the event. Its registrations are removed too.

## How the code works (for your presentation)
| File | Purpose |
|---|---|
| `database.py` | Creates the three tables and the sample data |
| `app.py` | Routes (URLs), login, roles and validation |
| `templates/` | Jinja2 pages; all extend `base.html` |
| `templates/_macros.html`, `_event_form.html` | Reusable pieces |
| `templates/error.html` | Friendly 400/403/404/405/500 page |
| `static/` | Stylesheet, JavaScript and Bootstrap files |

A request flows like this: browser -> route in `app.py` -> SQL query on SQLite -> Jinja2 template -> HTML page.

**Tables:** `registrations.user_id` points to `users.id` and `registrations.event_id` points to `events.id`
(a many-to-many relationship). `ON DELETE CASCADE` removes registrations of a deleted event.

**Likely viva questions**
- *How are passwords protected?* Only a salted hash from Werkzeug is stored; login compares hashes.
- *How are duplicates prevented?* A check in Python, plus `UNIQUE (user_id, event_id)` in the database.
- *How do roles work?* The session stores the user id; the `login_required(role)` decorator checks the role on every protected route.
- *How is SQL injection prevented?* Values are passed with `?` placeholders, never joined into the SQL text.
- *What is the CSRF token?* A secret hidden field so that other websites cannot submit forms as you.
- *Why can't the last seat be booked twice?* `BEGIN IMMEDIATE` locks the database while seats are counted and the row is inserted.

**Rules to know:** registration and cancellation are open only while an event is Upcoming. Status is changed by the
admin; it does not change automatically with the date.

## Git workflow

```
main ──●──────●(merge database)──●(merge backend)──●(merge frontend)
        \    /  \               /  \              /
        database  └── backend ─┘    └─ frontend ─┘
```

`main` always holds working, merged code. Each area is developed on its own branch.
The app runs fully only after all three branches are merged.

### 1. One-time setup
```
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
git init
git branch -M main
```

### 2. The commits (run in this order, from the project folder)
If you work as a team, each member should run and commit their own branch (see "Team workflow").

```
git add .gitignore requirements.txt
git commit -m "chore: set up project with gitignore and requirements"
git add README.md
git commit -m "docs: add README with setup and workflow"

git checkout -b database
git add database.py
git commit -m "feat(db): add users, events and registrations schema with sample data"
git checkout main
git merge --no-ff database -m "merge: database branch into main"

git checkout -b backend
git add app.py
git commit -m "feat(backend): add authentication, event and registration routes"
git checkout main
git merge --no-ff backend -m "merge: backend branch into main"

git checkout -b frontend
git add static/vendor
git commit -m "chore(ui): add Bootstrap 5 and Bootstrap Icons"
git add templates/base.html templates/_macros.html static/css static/js
git commit -m "feat(ui): add base layout, theme and scripts"
git add templates/index.html templates/login.html templates/register.html
git commit -m "feat(ui): add home, login and registration pages"
git add templates/events.html templates/event_details.html
git commit -m "feat(ui): add event listing and details pages"
git add templates/student_dashboard.html templates/my_registrations.html
git commit -m "feat(ui): add student dashboard and registrations pages"
git add templates/admin_dashboard.html templates/add_event.html templates/edit_event.html templates/_event_form.html templates/manage_registrations.html
git commit -m "feat(ui): add admin dashboard and management pages"
git add templates/error.html
git commit -m "feat(ui): add friendly error page"
git checkout main
git merge --no-ff frontend -m "merge: frontend branch into main"

git status
git log --oneline --graph --all
```

### 3. Push to GitHub
Create an **empty** repository on GitHub (no README, no .gitignore), then:
```
git remote add origin https://github.com/YOUR-USERNAME/college_event_management.git
git push -u origin main
git push origin database backend frontend
```
GitHub opens a browser window or asks for a personal access token; your account password will not work.

### Team workflow
1. The first member runs step 1, the two `main` commits, adds the remote and pushes `main`. Then add teammates under **Settings > Collaborators**.
2. Teammates run `git clone <url>`, set their own name and email, and copy their files into the clone.
3. Order: database member first, then backend, then frontend. Each runs `git checkout main`, `git pull`, their branch's commands up to the last commit, then `git push -u origin <branch>`.
4. Open a **Pull Request** on GitHub into `main`, have a teammate review it, and merge. This replaces the local merge.

### Merging later changes
```
git checkout main
git pull
git checkout -b feature/short-name
# edit files
git add .
git commit -m "feat: describe the change"
git checkout main
git merge --no-ff feature/short-name
git push
```
If Git reports a conflict, open the file, keep the correct lines, delete the `<<<<<<<`, `=======` and `>>>>>>>`
markers, then `git add <file>` and `git commit`.

`college_events.db` and `.secret_key` are in `.gitignore`: user data and secrets do not belong on GitHub.
