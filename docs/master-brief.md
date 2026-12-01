# EXAMHUB — EXAMINATION MANAGEMENT PORTAL V2
## Complete Master Development and UI/UX Implementation Prompt

## 1. Role and project objective

Act as a senior full-stack software engineer, software architect, database architect, product designer, UI/UX engineer, security engineer and quality assurance engineer.

Your responsibility is to design, develop, integrate, test and deliver a complete, production-quality Examination Management Portal V2, branded as **ExamHub**.

Tagline: Examinations, simplified.

The application must streamline examination management for educational institutions by providing a centralised platform for administrators, examiners and students.

The application must support:

- Examination and course management.
- Examiner assignment and scheduling.
- Examination lifecycle management.
- Examination slot creation.
- Student examination discovery and booking.
- Transactional booking and capacity management.
- Rubric-based student evaluation.
- Result publication and scorecards.
- Automated examination reminders.
- Monthly examination reports.
- Asynchronous examination history exports.
- Real-time application statistics.
- Notifications and activity tracking.
- Secure role-based authentication and authorisation.

The final application must be suitable for academic submission, live demonstrations, technical evaluation and viva examinations.

Do not create a superficial prototype, static dashboard or partially functional application. Implement every mandatory functionality with actual backend logic, persistent database storage and fully integrated frontend interfaces.

The application should look and behave like a professionally developed commercial SaaS product rather than a conventional college assignment.

Read the official project specification carefully before implementation. If any instruction in this prompt conflicts with the official academic requirements, prioritise the official requirements.

Use the three attached Admin, Examiner and Student dashboard reference images as visual inspiration.

---

# PART A — TECHNICAL ARCHITECTURE

## 2. Mandatory technology stack

Strictly adhere to the technologies permitted by the official EMP-V2 project specification.

### Backend

- Python.
- Flask for REST API development.
- Flask Blueprints for modular routing.
- Flask-Security with session-based authentication or another authentication approach explicitly permitted by the specification.
- SQLite as the only application database.
- Python standard libraries wherever possible.

### Frontend

- Vue.js 3.
- Bootstrap 5.
- Custom CSS.
- Native JavaScript where appropriate.
- Chart.js for analytics and charts.
- Inline SVG icons.
- HTML5 form validation.

Prefer a lightweight Vue architecture that is easy to understand, maintain and demonstrate locally.

Vue CLI or advanced Vue tooling may be used only where necessary and permitted.

Jinja2 may only be used as an application entry point if required. Do not use Jinja2 for rendering application interfaces.

### Caching and background jobs

- Redis for application caching.
- Redis as the Celery message broker.
- Redis as the Celery task result backend.
- Celery for asynchronous background tasks.
- Celery Beat for scheduled jobs.

### Reports and communication

- SMTP email delivery using permitted Python functionality.
- HTML reports.
- CSV exports.
- Print-friendly scorecards using browser printing.

### Strictly prohibited technologies

Do not introduce:

- React.
- Angular.
- Next.js.
- Tailwind CSS.
- Material UI.
- Vuetify.
- Other CSS or UI frameworks.
- PostgreSQL.
- MySQL.
- MongoDB.
- Firebase.
- Supabase.
- Django.
- FastAPI.
- Node.js backend frameworks.
- Unapproved third-party libraries.
- External cloud databases.
- Mandatory paid services.
- Unnecessary external dependencies.

Dependencies required by the permitted frameworks may be used as appropriate. Review the official restrictions before introducing any additional standalone library.

The entire application must be demonstrable on a local machine.

Store permitted frontend assets locally wherever practical so that the application does not depend on internet connectivity during evaluation.

The database must be created programmatically. Manual database creation using DB Browser or similar tools is prohibited.

## 3. Application architecture

Create a modular architecture consisting of:

1. Vue.js frontend.
2. Flask REST API.
3. Authentication and role-based authorisation layer.
4. Business logic and service layer.
5. SQLite persistence layer.
6. Redis caching layer.
7. Celery background worker.
8. Celery Beat scheduler.
9. SMTP email service.
10. Local authenticated export storage.

Separate business logic from API controllers.

Centralise:

- Authentication.
- Authorisation.
- API communication.
- Validation.
- Error handling.
- Configuration.
- Cache management.
- Database transactions.
- Notification generation.
- Date and time handling.

Avoid unnecessary microservices and complicated architecture that would make the project difficult to explain during the viva.

SQLite must remain the authoritative source of application data.

Redis must not replace SQLite as the permanent application database.

## 4. Suggested project structure

Maintain a clean, organised repository.

```text
ExamHub/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── models/
│   │   ├── routes/
│   │   │   ├── auth.py
│   │   │   ├── admin.py
│   │   │   ├── examiner.py
│   │   │   ├── student.py
│   │   │   ├── courses.py
│   │   │   ├── examinations.py
│   │   │   ├── slots.py
│   │   │   ├── bookings.py
│   │   │   ├── evaluations.py
│   │   │   ├── results.py
│   │   │   ├── notifications.py
│   │   │   └── reports.py
│   │   ├── services/
│   │   ├── tasks/
│   │   ├── utils/
│   │   └── templates/
│   ├── tests/
│   ├── init_db.py
│   ├── seed.py
│   ├── run.py
│   ├── celery_worker.py
│   └── requirements.txt
├── frontend/
│   ├── assets/
│   ├── components/
│   ├── layouts/
│   ├── views/
│   │   ├── auth/
│   │   ├── admin/
│   │   ├── examiner/
│   │   └── student/
│   ├── services/
│   ├── styles/
│   ├── utils/
│   ├── app.js
│   └── index.html
├── instance/
├── exports/
├── docs/
├── scripts/
├── README.md
├── .env.example
└── .gitignore
```

Adapt the directory structure if necessary while retaining separation of concerns.

If an existing repository is available, inspect it before making changes. Reuse functioning components instead of unnecessarily rebuilding the entire application.

---

# PART B — PREMIUM UI/UX DESIGN SYSTEM

## 5. Overall visual direction

Create a sophisticated, modern academic SaaS platform inspired by the three attached dashboard screenshots.

Retain the strongest aspects of the reference designs:

- Dark midnight navigation sidebar.
- Role-specific pastel accent colours.
- Large, visually distinctive hero cards.
- Soft lavender-grey application background.
- White dashboard cards.
- Minimal outline icons.
- Clean typography.
- Elegant analytical visualisations.
- Spacious, organised layouts.
- Modern status indicators.
- Distinct visual identities for each user role.

Improve the reference designs through:

- Better information hierarchy.
- More functional navigation.
- Improved responsive behaviour.
- Consistent internal page design.
- Advanced scheduling interfaces.
- Professional data tables.
- Multi-step examination creation.
- Refined evaluation workflows.
- Better accessibility.
- Meaningful visual feedback.
- Dynamic content and contextual actions.

Do not simply reproduce the screenshots.

The reference screenshots include features such as invigilation, question papers, approvals and hall tickets. These are visual references, not mandatory requirements.

Adapt the design to the official examination management functionality rather than blindly implementing unrelated features.

## 6. Brand identity

Application name: ExamHub.

Tagline: Examinations, simplified.

Create a minimal, recognisable logo combining a geometric academic document, calendar, graduation or examination symbol.

The logo should maintain the same structure across all three roles while adapting to the role-specific accent colour.

The platform should communicate trust, organisation, academic professionalism and operational efficiency.

Avoid generic educational illustrations, excessive gradients, cartoonish graphics and outdated dashboard styling.

## 7. Complete colour palette

Implement global design tokens using CSS variables.

### Shared colours

- Main sidebar: #0C1020
- Elevated sidebar surface: #171C30
- Main application background: #F4F5FC
- Card background: #FFFFFF
- Primary text: #0C1020
- Secondary text: #64748B
- Muted text: #94A3B8
- Borders: #E2E5EF
- Success: #16A34A
- Warning: #D97706
- Danger: #DC2626
- Information: #2563EB

### Administrator — Rose and Burgundy

- Primary: #FFA3B5
- Accent: #9F1339
- Deep accent: #3F1029
- Soft surface: #FFF0F3

### Examiner — Periwinkle and Indigo

- Primary: #A5B4FC
- Accent: #4338CA
- Deep accent: #1F1E5C
- Soft surface: #EEF2FF

### Student — Mint and Teal

- Primary: #5EEAD4
- Accent: #0F766E
- Deep accent: #0C333D
- Soft surface: #E6F7F4

Apply the role theme dynamically using CSS variables and a data-role attribute after authentication.

Use role-specific colours for:

- Active sidebar navigation.
- Primary action buttons.
- Selected controls.
- Icon backgrounds.
- Hero decorations.
- Links.
- Charts.
- Progress indicators.
- Calendar selections.
- Focus states.

Use dark text on light pastel buttons to maintain readability.

Do not replace semantic success, warning and error colours with role accent colours.

All three dashboards must share a common design language while maintaining their individual visual identities.

## 8. Typography, spacing and visual styling

Use Inter if available locally, with a modern system sans-serif fallback.

Typography specifications:

- Main page headings: 28–32px, font weight 700.
- Section headings: 17–20px, font weight 600.
- Dashboard metrics: 30–36px, font weight 700.
- Body text: 14px.
- Table content: 13–14px.
- Supporting labels: 12px.
- Uppercase eyebrow labels: 11px with subtle letter spacing.

Layout specifications:

- Desktop sidebar width: 248px.
- Collapsed sidebar width: 72px.
- Main content padding: 24–32px.
- Dashboard grid spacing: 20–24px.
- Standard card radius: 16px.
- Hero banner radius: 20px.
- Button and input radius: 8–10px.
- Standard button height: 40–44px.
- Consistent 4px and 8px spacing system.
- Subtle borders and restrained shadows.

Override default Bootstrap styles using custom CSS.

The application must not resemble a stock Bootstrap Admin template.

Avoid:

- Excessive gradients.
- Glassmorphism throughout the interface.
- Unnecessary animations.
- Overly rounded components.
- Excessive whitespace.
- Oversized headings.
- Inconsistent icon styles.
- Cluttered dashboards.
- Unnecessary decorative charts.

## 9. Global application layout

Create a reusable Vue application shell.

### Sidebar

Implement:

- ExamHub branding.
- Current role indicator.
- Role-specific navigation.
- Consistent outline icons.
- Highlighted active navigation.
- Collapsible navigation groups where appropriate.
- Expand and collapse functionality.
- Tooltips in collapsed mode.
- Relevant notification counters.
- Profile section.
- Logout action.

On mobile devices, use a Bootstrap offcanvas navigation drawer.

### Top navigation

Implement:

- Dynamic page title.
- Page description.
- Breadcrumbs for internal pages.
- Global search.
- Notification bell.
- Unread notification count.
- User avatar with initials.
- User name.
- Role or department information.
- Profile dropdown.
- Logout.
- Theme controls if dark mode is implemented.

Global search must return actual role-authorised records.

Implement a Ctrl+K keyboard shortcut for search.

Do not introduce non-functional global search fields.

### Standard internal page structure

Every management page should contain:

- Page heading.
- Contextual description.
- Primary action where appropriate.
- Search.
- Filters.
- Record count.
- Responsive content.
- Pagination where necessary.
- Loading states.
- Empty states.
- Error states.
- Contextual actions.

Use Bootstrap modals or slide-in panels for quick actions and record inspection.

Use dedicated pages for complex forms.

## 10. Reusable Vue component library

Develop reusable components such as:

- AppLayout
- AppSidebar
- AppHeader
- PageHeader
- HeroBanner
- StatCard
- StatusBadge
- DataTable
- SearchBar
- FilterPanel
- Pagination
- CalendarView
- SlotCard
- ExaminationCard
- TimelineStepper
- FormField
- ConfirmDialog
- NotificationDropdown
- EmptyState
- SkeletonLoader
- ChartCard
- ProgressIndicator
- Scorecard
- ToastNotification
- ExportStatusCard
- ErrorState
- LoadingButton
- DetailPanel

Avoid duplicating entire components merely to change role colours.

Maintain consistent visual behaviour across all roles.

## 11. Interaction and accessibility requirements

Implement:

- Button hover and pressed states.
- Smooth sidebar transitions.
- Animated dropdown appearance.
- Loading skeletons.
- Form validation feedback.
- Toast notifications.
- Confirmation dialogs.
- Accessible focus indicators.
- Helpful tooltips.
- Meaningful empty states.
- Progress bar transitions.
- Unsaved-change warnings.
- Disabled and loading button states.
- Custom 403, 404 and application error screens.

Use subtle transitions of approximately 150–220ms.

Respect reduced-motion preferences.

Ensure:

- Appropriate colour contrast.
- Semantic HTML.
- Associated input labels.
- Keyboard-accessible navigation.
- Logical focus order.
- Accessible modals.
- Touch-friendly controls.
- Status indicators that do not rely exclusively on colour.
- Accessible chart summaries.
- Clear and descriptive error messages.

Every interactive element must perform its advertised function.

## 12. Responsive design

Support the following screen sizes:

- 1920px desktop.
- 1440px desktop.
- 1280px laptop.
- 1024px laptop or tablet.
- 768px tablet.
- 390px mobile.
- 320px small mobile.

Desktop:

- Fixed or collapsible sidebar.
- Multi-column dashboard grids.
- Expanded analytics and tables.

Tablet:

- Collapsible navigation.
- Two-column KPI cards.
- Responsive tables.
- Adaptable content panels.

Mobile:

- Offcanvas sidebar.
- Compact header.
- Stacked hero content.
- Responsive KPI grids.
- Card-based examination listings.
- Scrollable tables where appropriate.
- Full-width forms.
- Touch-friendly booking controls.

Prevent unintended horizontal overflow, overlapping components and clipped content.

Ensure calendars, tables, dialogs, charts and forms remain usable on smaller screens.

---

# PART C — DATABASE AND AUTHENTICATION

## 13. Database architecture

Create a normalised SQLite database programmatically.

Implement appropriate:

- Primary keys.
- Foreign keys.
- Unique constraints.
- Partial unique indexes.
- Check constraints where applicable.
- Query indexes.
- Validation rules.
- Creation and modification timestamps.

Enable SQLite foreign-key enforcement on every relevant database connection.

Use parameterised SQL queries or an explicitly permitted database access approach.

Create the following entities.

### Users

- User ID
- Full name
- Email
- Password hash
- Role
- Account status
- Created timestamp
- Updated timestamp
- Last login

### Student Profiles

- Student ID
- User ID
- Enrollment number
- Contact number
- Department
- Academic year
- Program
- Additional profile information

### Examiner Profiles

- Examiner ID
- User ID
- Employee or faculty ID
- Department
- Contact information
- Status

### Courses

- Course ID
- Course code
- Course name
- Description
- Status
- Created timestamp
- Updated timestamp

### Examinations

- Examination ID
- Course ID
- Examination name
- Description
- Examination type
- Duration
- Maximum marks
- Examination instructions
- Examination start date
- Examination end date
- Slot creation start timestamp
- Slot creation end timestamp
- Slot booking start timestamp
- Slot booking end timestamp
- Examination status
- Result publication status
- Result publication timestamp
- Created timestamp
- Updated timestamp

Supported examination types:

- Viva
- Practical
- Project Demo
- Assessment

### Examiner Assignments

- Assignment ID
- Examination ID
- Examiner ID
- Assignment status
- Assignment timestamp

Support multiple examiners per examination and multiple examinations per examiner.

Prevent duplicate examiner assignments.

### Examination Rubrics

- Rubric ID
- Examination ID
- Criterion name
- Maximum marks
- Weightage
- Description
- Display order

### Examination Slots

- Slot ID
- Examination ID
- Examiner ID
- Date
- Start time
- End time
- Maximum student capacity
- Available seats
- Status
- Optional meeting link
- Optional venue
- Created timestamp
- Updated timestamp

Slot statuses:

- Available
- Full
- Cancelled
- Completed

### Bookings

- Booking ID
- Student ID
- Examination ID
- Slot ID
- Booking timestamp
- Booking status
- Cancellation timestamp
- Cancellation reason

Booking statuses:

- Booked
- Cancelled
- Completed

Add additional statuses only when necessary and ensure they are consistently supported.

### Evaluations

- Evaluation ID
- Booking ID
- Student ID
- Examiner ID
- Total marks
- Overall remarks
- Evaluation timestamp
- Evaluation status

### Evaluation Scores

- Score ID
- Evaluation ID
- Rubric ID
- Marks awarded
- Criterion-specific remarks

### Notifications

- Notification ID
- User ID
- Notification type
- Title
- Message
- Read status
- Related entity information
- Created timestamp

### Export Jobs

- Export ID
- Student ID
- Celery task ID
- Export status
- File location
- Requested timestamp
- Completion timestamp
- Error details

### Monthly Reports

- Report ID
- Reporting month
- Reporting year
- Generated report content or file reference
- Generation timestamp
- Delivery status

### Audit Logs

- Audit ID
- Acting user
- Action performed
- Entity type
- Entity ID
- Previous values
- Updated values
- Reason where appropriate
- Timestamp

### Notification Delivery Logs

Maintain delivery records for examination reminders, monthly reports and result publication emails.

Include sufficient information to minimise duplicate deliveries during task retries.

Additional tables may be introduced only when necessary.

Generate an accurate ER diagram based on the final implemented database.

Preserve examination, booking and evaluation history.

Prefer archiving or deactivation over destructive deletion of historically referenced records.

Implement actual deletion where safe and appropriate.

## 14. Authentication and authorisation

Implement a unified user model supporting three roles:

- Admin
- Examiner
- Student

### Authentication rules

1. Exactly one Admin must exist.
2. Admin must be created programmatically during database initialisation.
3. Repeated initialisation must not create additional Admin accounts.
4. Admin registration must not be publicly available.
5. Examiners must be created by Admin.
6. Students must be able to self-register.
7. Public registration must always assign the Student role.
8. Users must not be allowed to modify their own roles.
9. Deactivated users must not access protected APIs.
10. Authentication and authorisation must be enforced on the backend.

Implement:

- Unified login.
- Student registration.
- Secure password hashing.
- Session management.
- Logout.
- Role-based redirection.
- Profile management.
- Password changes.
- Account activation and deactivation.
- CSRF protection for session-authenticated state-changing requests.
- Secure cookie settings.
- Resource ownership validation.

Frontend route protection alone is insufficient.

Users must not gain unauthorised access by modifying URLs, IDs, request payloads or frontend state.

## 15. Authentication UI

Create a premium split-screen login page.

### Left panel

- Midnight navy background.
- ExamHub logo.
- Application tagline.
- Subtle geometric patterns.
- Refined product introduction.
- Brief explanation of the platform.

### Right panel

- Clean authentication form.
- Email field.
- Password field.
- Show/hide password.
- Sign-in button.
- Student registration link.
- Validation messages.
- Loading and failure states.

Use a neutral indigo accent before authentication.

Automatically apply the correct role-specific theme after successful login.

Create a consistent registration screen for Students.

Do not provide public Admin or Examiner registration options.

---

# PART D — EXAMINATION LIFECYCLE

## 16. Examination lifecycle management

Implement the following official lifecycle:

Draft → Slot Creation → Booking Open → Closed → Completed

Maintain result publication as a separate controlled state.

Admin must be able to:

- Create examinations in Draft state.
- Configure examination dates and timelines.
- Assign examiners.
- Create examination rubrics.
- Open and close examiner slot creation.
- Open and close student booking.
- Monitor examination progress.
- Review submitted evaluations.
- Publish examination results.

An active phase must satisfy both the configured timestamp window and the corresponding Admin-controlled status.

Manually opening a phase must not bypass an invalid timeline.

Implement backend validation for:

- Start timestamps preceding end timestamps.
- Slot creation preceding student booking.
- Student booking ending before the relevant examination sessions.
- Examination slots occurring within the configured examination period.
- Valid examination durations.
- Valid lifecycle transitions.
- Prevention of booking after deadlines.
- Prevention of slot creation outside the permitted period.
- Protection of completed examinations.
- Protection of rubrics associated with submitted evaluations.

Support closing slot creation before booking opens without incorrectly allowing examiner modifications.

Define the policy for reopening a previously closed phase and document it. Do not allow reopening to bypass existing booking or evaluation protections.

Display the lifecycle through a professional visual timeline component.

---

# PART E — ADMINISTRATOR INTERFACE

## 17. Admin dashboard

Use the Rose and Burgundy visual identity.

Create a comprehensive Examination Control Centre.

### Navigation

- Overview
- Courses
- Examinations
- Examiners
- Students
- Slots and Bookings
- Results and Evaluations
- Reports and Analytics
- Notifications
- Settings

### Hero banner

Create a large midnight navy hero card with subtle burgundy geometric shapes.

Display:

- Current examination activity.
- Active examinations.
- Important booking deadlines.
- Pending result publications.
- Contextual quick actions.

Primary action: Create Examination.

Secondary action: Manage Schedule.

Display compact, actual examination metrics on the right side of the banner.

### KPI cards

Display:

- Total courses.
- Total examinations.
- Total students.
- Total examiners.
- Total examination slots.
- Total bookings.
- Pending evaluations.
- Published results.

Each KPI card should include:

- Role-coloured icon background.
- Relevant icon.
- Metric label.
- Prominent numerical value.
- Contextual supporting statistic.
- Optional sparkline when genuine historical data exists.

### Main dashboard layout

Use an approximately 60:40 asymmetric content grid on desktop.

Left column:

- Examination schedule.
- Recent bookings.
- Examination lifecycle overview.

Right column:

- Items requiring attention.
- Pending evaluations.
- Results awaiting publication.
- Examiner availability.
- Upcoming deadlines.

Below these, implement analytical visualisations for:

- Examination booking trends.
- Examination status distribution.
- Examiner workload.
- Popular examinations.
- Monthly examination activity.
- Evaluation completion rates.
- Slot capacity utilisation.

All statistics and charts must be derived from SQLite through Flask APIs.

Do not generate fake analytical data.

## 18. Course management

Implement complete course management:

- Create courses.
- View courses.
- Edit courses.
- Remove eligible courses.
- Archive historically referenced courses.
- Activate and deactivate courses.
- Search and filter courses.
- View associated examinations.

Design a professional management interface with searchable tables, filters, contextual actions and clear status indicators.

Validate unique course codes.

Prevent destructive actions that would invalidate historical examination records.

## 19. Examination management

Implement:

- Create examinations.
- Edit examination details.
- Configure examination types.
- Configure examination duration.
- Set maximum marks.
- Configure examination instructions.
- Configure examination timelines.
- Assign examiners.
- Manage rubrics.
- Manage examination phases.
- View examination statistics.
- View examination history.
- Manage and publish results.

### Examination creation wizard

Build a polished six-step creation process:

Step 1: Basic information.

Step 2: Examination configuration.

Step 3: Timeline configuration.

Step 4: Examiner assignment.

Step 5: Rubric configuration.

Step 6: Review and confirmation.

Include:

- Visual step indicator.
- Previous and next buttons.
- Validation at every step.
- Preserved form values.
- Review summary.
- Clear completion feedback.

### Examination details workspace

Provide tabs for:

- Overview
- Timeline
- Assigned Examiners
- Rubric
- Slots
- Bookings
- Evaluations
- Results
- Activity History

Display the examination lifecycle prominently.

Provide contextual buttons for opening and closing examination phases.

All changes must be validated on the backend.

## 20. Examiner management

Admin must be able to:

- Create examiner accounts.
- Edit examiner profiles.
- Activate and deactivate examiner accounts.
- Assign examinations.
- Remove eligible examination assignments.
- View examiner schedules.
- View examiner workload.
- View pending and completed evaluations.
- Search and filter examiners.
- View examiner history.

Do not expose stored password hashes.

Ensure deactivation does not silently abandon existing bookings or evaluations. Require an appropriate reassignment or resolution workflow where necessary.

## 21. Student management

Admin must be able to:

- View registered students.
- Search by name, email or enrollment number.
- Filter by department, program and academic year.
- View individual student profiles.
- View examination history.
- View booking history.
- View evaluations.
- View published and unpublished results.
- Activate and deactivate accounts.

Preserve historical student records.

Restrict access to sensitive information based on administrative requirements.

## 22. Slot and booking management

Create a centralised examination scheduling workspace.

Provide:

- Calendar view.
- List view.
- Date filters.
- Examination filters.
- Examiner filters.
- Slot status filters.
- Capacity indicators.
- Booking status indicators.
- Searchable booking records.

Admin must be able to:

- View all examiner slots.
- View all bookings.
- View available and booked seats.
- Inspect booking details.
- Reschedule examination slots in exceptional situations.
- Reschedule individual bookings.
- Reassign students to another examiner.
- Change assigned examiners when required.
- Manage exceptional scheduling changes.
- Access historical booking records.

### Administrative rescheduling workflow

Display original and proposed booking details side by side.

Require:

- Valid target examination slot.
- Sufficient destination capacity.
- No student timing conflicts.
- Valid examiner assignment.
- Valid examiner availability.
- Confirmation before applying changes.
- Reason for the administrative override.

Perform rescheduling transactionally.

If any validation fails, preserve the original booking.

Create an audit log containing previous and updated details.

Notify affected students and examiners.

Do not silently overwrite completed evaluations.

## 23. Result management

Create a dedicated result publication workspace.

Display:

- Student information.
- Examination information.
- Examiner information.
- Booking details.
- Criterion-wise marks.
- Total marks.
- Maximum marks.
- Overall remarks.
- Evaluation status.
- Publication status.

Admin must be able to:

- Review submitted evaluations.
- Identify pending evaluations.
- Review evaluation completion statistics.
- Publish examination results.
- Inspect historical results.

Validate that required evaluations are complete before publication.

Show a confirmation dialog containing the number of results to be published.

Prevent students from accessing unpublished results through APIs, exports, notifications or analytics.

Generate in-app and email notifications when results are published.

## 24. Admin reporting and analytics

Implement a dedicated reports interface with:

- Date-range filters.
- Examination filters.
- Course filters.
- Examiner workload analytics.
- Booking statistics.
- Slot utilisation.
- Evaluation completion rates.
- Monthly examination reports.
- Historical reports.
- Report preview functionality.

Use actual database queries and Chart.js.

Do not display pass-rate statistics unless a defined and documented passing criterion exists.

---

# PART F — EXAMINER INTERFACE

## 25. Examiner dashboard

Use the Periwinkle and Indigo visual identity.

Create a polished Faculty Workspace.

### Navigation

- Overview
- Assigned Examinations
- My Schedule
- Manage Slots
- Booked Students
- Evaluation Workspace
- Examination History
- Notifications
- Profile

### Hero banner

Display:

- Personalised greeting.
- Pending evaluations.
- Upcoming examination sessions.
- Relevant deadlines.

Primary action: Continue Evaluation.

Secondary action: Create Slots.

Display a circular evaluation completion indicator on the right.

Calculate progress using actual assigned booking and evaluation records.

### KPI cards

Display:

- Assigned examinations.
- Created examination slots.
- Booked students.
- Pending evaluations.

### Main dashboard

Left column:

- Evaluation queue.
- Assigned examinations.
- Examination-wise evaluation progress.

Right column:

- Upcoming sessions.
- Important deadlines.
- Slot availability.
- Recent notifications.

Use progress bars to display evaluation completion.

## 26. Assigned examinations

Examiners must only access examinations assigned to them.

Display:

- Examination name.
- Course.
- Examination type.
- Examination duration.
- Maximum marks.
- Examination instructions.
- Assigned examiner details where relevant.
- Slot creation timeline.
- Student booking timeline.
- Examination status.
- Evaluation rubric.
- Relevant deadlines.

Provide contextual actions to create slots or evaluate students.

## 27. Examiner slot management

Create a premium scheduling workspace.

Implement:

- Month calendar view.
- Week calendar view.
- List view.
- Date navigation.
- Examination selection.
- Slot creation.
- Start and end time inputs.
- Capacity configuration.
- Optional venue.
- Optional meeting link.
- Existing slot indicators.
- Availability and occupancy indicators.
- Slot preview.
- Slot editing.
- Slot removal before student booking begins.

Use clear visual indicators for:

- Available slots.
- Full slots.
- Cancelled slots.
- Completed slots.

Prevent:

- Slot creation outside the permitted creation period.
- Slot creation for unassigned examinations.
- Overlapping examiner slots.
- Invalid date and time ranges.
- Invalid examination duration.
- Non-positive capacity.
- Protected slot modification after booking begins.
- Unauthorised slot access.

Document how capacity relates to the examination duration, particularly where multiple students share a slot.

Display clear backend-generated conflict warnings.

## 28. Booked students

Examiners must only access students booked into their own slots.

Display:

- Student name.
- Enrollment number.
- Examination.
- Course.
- Slot date.
- Slot time.
- Booking status.
- Evaluation status.

Provide:

- Search.
- Filters.
- Student detail inspection.
- Direct access to the evaluation workspace.
- Relevant examination information.

Prevent examiner access to unrelated students.

## 29. Evaluation workspace

Design this as one of the most polished interfaces in the application.

Use a two-column desktop layout.

### Left panel

- Student profile summary.
- Enrollment number.
- Examination information.
- Course.
- Booking details.
- Examination instructions.
- Previous draft information where available.

### Right panel

- Dynamically loaded rubric criteria.
- Criterion descriptions.
- Maximum marks.
- Marks input.
- Criterion-specific remarks.
- Overall evaluation feedback.

### Sticky evaluation summary

Display:

- Total marks awarded.
- Examination maximum marks.
- Evaluation completion progress.
- Save Draft button.
- Submit Final Evaluation button.

Automatically update totals when marks change.

Provide:

- Input validation.
- Unsaved-change warnings.
- Submission confirmation.
- Draft saving.
- Final submission.
- Clear success and failure states.

### Rubric scoring rules

Use one consistent scoring model.

- Sum of criterion maximum marks must equal the examination maximum marks.
- Criterion weightages must total 100%.
- Weightages should correspond proportionally to criterion maximum marks, allowing documented rounding tolerance.
- Awarded marks must remain between zero and the criterion maximum marks.
- Total marks equal the sum of awarded criterion marks.
- Do not apply weightages again and accidentally double-weight scores.

Validate marks and calculate final totals on the backend.

Never trust frontend-calculated marks.

Prevent:

- Duplicate final evaluations.
- Evaluation of cancelled bookings.
- Evaluation of unrelated students.
- Unauthorised changes to submitted evaluations.
- Rubric modification that invalidates existing evaluations.

Examiners must be able to mark their own examination sessions as completed.

An examiner must not mark an entire multi-examiner examination globally completed while other examiners have unresolved work.

---

# PART G — STUDENT INTERFACE

## 30. Student dashboard

Use the Mint and Teal visual identity.

Create a welcoming, modern academic dashboard.

### Navigation

- Overview
- Explore Examinations
- My Bookings
- Examination History
- Results and Scorecards
- Downloads and Exports
- Notifications
- Profile

### Hero banner

Display the student's next booked examination.

Include:

- Examination name.
- Course.
- Examination type.
- Examination date.
- Examination time.
- Assigned examiner.
- Venue or meeting information.

Primary action: View Booking.

Secondary action: Explore Examinations.

Display a functional countdown showing days, hours and minutes until the next examination.

Calculate the countdown using the actual scheduled examination timestamp.

If no upcoming examination exists, display a meaningful empty state encouraging examination discovery.

### KPI cards

Display:

- Available examinations.
- Available slots.
- Upcoming examinations.
- Completed examinations.
- Average published examination score.

### Main dashboard

Left column:

- Upcoming examinations.
- Current bookings.
- Available examinations.

Right column:

- Academic performance chart.
- Recent published results.
- Important booking deadlines.
- Notifications.

Do not calculate student-facing metrics using unpublished marks.

## 31. Examination discovery

Create a premium examination catalogue.

Provide card and list views.

Each examination card should display:

- Course initials or icon.
- Examination name.
- Course name.
- Course code.
- Examination type.
- Examination duration.
- Maximum marks.
- Available slots.
- Booking deadline.
- Examination status.
- View Details button.
- Book Slot button when eligible.

Implement functional:

- Search.
- Sorting.
- Course filters.
- Examination type filters.
- Status filters.
- Availability filters.
- Date filters.

Students must not be able to access administrative examination configurations.

## 32. Student booking experience

Create a professional reservation-style examination booking interface.

### Booking workflow

Step 1: Review examination information and instructions.

Step 2: Select an examination date using an interactive calendar.

Step 3: Select an available time slot.

Step 4: Review examiner, date, time, venue and instructions.

Step 5: Confirm the booking.

Step 6: Display successful booking confirmation.

Include a dynamic booking summary panel.

Available slots should display remaining capacity.

Unavailable slots must be visibly disabled.

Provide clear status indicators:

- Available
- Full
- Cancelled
- Completed

After successful booking, display:

- Booking reference.
- Examination details.
- Assigned examiner.
- Date and time.
- Venue or meeting link.
- Booking status.
- Relevant cancellation deadline.

Handle situations where a slot becomes unavailable before confirmation.

Do not present a successful booking until the backend transaction has committed.

## 33. My Bookings

Provide separate sections for:

- Upcoming bookings.
- Completed bookings.
- Cancelled bookings.

Allow students to:

- View booking details.
- View assigned examiner.
- View examination instructions.
- View venue or meeting link.
- View booking status.
- Cancel eligible bookings.
- View cancellation deadlines.
- Access examination history.

Require confirmation before cancellation.

Restore slot capacity after successful cancellation.

Do not allow cancellation after the permitted deadline.

## 34. Results and scorecards

Create a professional academic performance workspace.

Display:

- Published results.
- Overall average percentage.
- Score trends.
- Course-wise performance.
- Criterion-wise marks.
- Examiner feedback.
- Result publication dates.

Create an individual scorecard containing:

- Student name.
- Enrollment number.
- Examination information.
- Course information.
- Examiner details.
- Criterion-wise marks.
- Maximum marks.
- Marks obtained.
- Percentage.
- Overall feedback.
- Publication date.

Implement print-friendly scorecards using browser printing and CSS print styles.

Allow students to save the printed scorecard as a PDF through the browser.

Do not introduce prohibited PDF-generation dependencies.

## 35. Downloads and exports

Create a professional export history page.

Display:

- Requested exports.
- Request dates.
- Export statuses.
- Completion dates.
- Authenticated download actions.
- Failure information where appropriate.

Supported export statuses:

- Queued
- Processing
- Completed
- Failed

Provide an Export Examination History action.

The UI must reflect actual Celery task state, not artificial progress animations.

Use periodic polling or another permitted mechanism to retrieve task status.

## 36. Student profile

Allow students to:

- View profile information.
- Edit permitted personal information.
- Edit permitted academic information.
- Update contact information.
- Change passwords.

Students must not be able to access another student's bookings, evaluations, profile information or export files.

---

# PART H — CRITICAL BUSINESS LOGIC

## 37. Transactional booking and concurrency

Treat booking integrity as a critical requirement.

Enforce:

- One valid booking per student per examination.
- No duplicate active bookings.
- No additional booking after a completed examination.
- No overbooking beyond slot capacity.
- No booking outside the permitted window.
- No booking for cancelled, completed or full slots.
- No booking for invalid examinations.
- No conflicting examination timings for a student.
- No cancellation after the booking deadline.

Do not rely on Redis or frontend validation for authoritative booking decisions.

Use SQLite transactions and database-level constraints.

Use an appropriate atomic write transaction, such as BEGIN IMMEDIATE, for booking operations.

### Booking transaction

1. Validate the authenticated Student.
2. Validate examination eligibility.
3. Validate examination status.
4. Validate the booking timeline.
5. Validate slot status.
6. Check actual available capacity.
7. Check existing bookings.
8. Check student timing conflicts.
9. Reserve the seat.
10. Create the booking.
11. Update slot availability.
12. Update slot status.
13. Create the persistent notification.
14. Commit the transaction.

Roll back the entire transaction if any mandatory step fails.

Handle temporary SQLite write contention appropriately.

Use database constraints or a partial unique index to prevent duplicate non-cancelled bookings while preserving cancellation history.

A cancelled booking may be replaced only if the examination remains eligible and the booking window is still open.

### Capacity management

- Available seats must never become negative.
- Available seats must never exceed maximum capacity.
- Slots must automatically become Full when capacity is reached.
- A Full slot should return to Available after valid cancellation where appropriate.
- Completed and Cancelled slots must not accidentally reopen.
- Capacity and status must remain consistent with actual booking records.

### Administrative rescheduling

Apply equivalent transactional protections.

Validate the destination before releasing the original reservation.

Update both slots and booking records atomically.

Preserve audit history.

Test simultaneous booking requests for the final available seat using separate database connections.

---

# PART I — REST API DEVELOPMENT

## 38. API architecture

Create clean, modular Flask REST APIs.

Suggested endpoint groups:

- /api/auth
- /api/profile
- /api/admin
- /api/courses
- /api/examinations
- /api/examiners
- /api/students
- /api/rubrics
- /api/slots
- /api/bookings
- /api/evaluations
- /api/results
- /api/notifications
- /api/reports
- /api/exports

Implement appropriate GET, POST, PUT, PATCH and DELETE operations.

Use:

- Consistent JSON structures.
- Appropriate HTTP status codes.
- Authentication checks.
- Role-based permission checks.
- Resource ownership checks.
- Input validation.
- Centralised error handling.
- Search and filtering.
- Pagination.
- Parameterised SQL.
- Meaningful error messages.

Use a consistent response structure for successful and failed API operations.

Never return:

- Password hashes.
- Private configuration.
- Application secrets.
- Unpublished marks to Students.
- Internal stack traces.
- Unauthorised user information.
- Unauthorised file paths.

Generate API documentation covering:

- Endpoint.
- HTTP method.
- Required role.
- Request parameters.
- Request body.
- Response format.
- Validation rules.
- Example responses.
- Error codes.

---

# PART J — REDIS CACHING

## 39. Redis implementation

Implement genuine Redis caching for:

- Frequently accessed examination listings.
- Examination details.
- Examination schedules.
- Examination rubrics.
- Suitable dashboard statistics.

Suggested cache expiration:

- Examination listings: 300 seconds.
- Examination details: 300 seconds.
- Examination schedules: 60 seconds.
- Examination rubrics: 600 seconds.
- Dashboard statistics: 60 seconds.

Use organised cache keys.

Account for role permissions and user-specific data when generating keys.

Invalidate relevant cache entries whenever underlying records are created, updated or deleted.

Implement cache invalidation for:

- Examination changes.
- Course changes.
- Rubric changes.
- Examiner assignments.
- Slot creation.
- Slot updates.
- Bookings.
- Cancellations.
- Rescheduling.
- Evaluation submission.
- Result publication.

Perform invalidation after successful database commits.

Never use cached slot availability to make final booking decisions.

Never expose one user's private information through shared cache entries.

When Redis caching is temporarily unavailable, permitted read operations should fall back to SQLite gracefully.

Clearly handle background-job unavailability separately; do not pretend Celery tasks were queued when Redis is unavailable.

Document:

- Cache keys.
- Cache expiration.
- Invalidation strategy.
- Cache hit verification.
- Cache failure behaviour.
- How to demonstrate Redis during the viva.

---

# PART K — CELERY BACKGROUND JOBS

## 40. Celery and Celery Beat architecture

Implement actual asynchronous and scheduled jobs using Celery and Redis.

Do not simulate background tasks using:

- Synchronous execution inside API requests.
- Artificial delays.
- JavaScript timers.
- Fake task completion states.
- In-memory background threads as a Celery replacement.

Configure a real Celery worker and Celery Beat scheduler.

Ensure tasks execute with the appropriate Flask application and database context.

## 41. Scheduled Job A — Daily examination reminders

Configure Celery Beat to run the reminder job daily at 8:00 AM Asia/Kolkata time by default.

Make the schedule configurable.

Send reminders to students with upcoming examinations within a clearly documented reminder window, such as the next 24 hours.

Use Email as the primary permitted reminder channel.

Each reminder must contain:

- Student name.
- Examination name.
- Course.
- Examination date.
- Examination time.
- Assigned examiner.
- Examination instructions.
- Venue or meeting link where available.

Exclude cancelled and completed bookings.

Create persistent in-app reminders where appropriate.

Track delivery attempts and minimise duplicate reminders for the same booking and reminder date.

Record failures and allow controlled retries.

## 42. Scheduled Job B — Monthly examination report

Generate a monthly examination report on the first day of every month.

Use the previous calendar month as the reporting period.

The report must include:

- Number of examinations conducted.
- Number of unique students evaluated.
- Number of completed bookings.
- Number of pending evaluations.
- Most active examiners.
- Examination completion statistics.
- Booking statistics.
- Slot utilisation where relevant.

Clearly define how each statistic is calculated.

Generate a professional HTML report with:

- ExamHub branding.
- Reporting period.
- Summary metrics.
- Examiner activity table.
- Examination statistics.
- Pending evaluation summary.
- Appropriate visual formatting.

Send the report to Admin using SMTP.

Save generated reports so they can be inspected inside the Admin dashboard.

Avoid duplicate report records for the same reporting month.

Provide a controlled manual generation option for demonstration purposes.

## 43. User-triggered asynchronous Job C — CSV export

Students must be able to export their examination history.

When an export is requested:

1. Validate the authenticated Student.
2. Create an Export Job record.
3. Queue a Celery task.
4. Return an asynchronous response with the job identifier.
5. Generate the CSV in the background.
6. Update the job status.
7. Store the generated file securely.
8. Notify the Student when the export is ready.
9. Provide an authenticated download action.

CSV columns must include:

- Student ID
- Examination Name
- Course
- Examination Date
- Examiner
- Marks Obtained
- Booking Status

Unpublished marks must be omitted or marked unavailable.

Prevent spreadsheet formula injection.

Ensure students can only download their own generated export files.

Provide appropriate handling for failed jobs and unavailable files.

Do not expose arbitrary filesystem paths.

## 44. Background job reliability

Implement:

- Task retries.
- Error handling.
- Logging.
- Idempotency where appropriate.
- Delivery tracking.
- Persistent task status.
- Configurable schedules.
- Manual test commands.
- Authenticated task-related actions.

Handle task submission failures clearly.

Do not falsely mark emails as delivered.

Use actual SMTP delivery when configured.

For local demonstrations, provide a development email outbox or documented local SMTP testing configuration.

Clearly distinguish:

- Emails captured locally.
- Emails sent successfully through SMTP.
- Failed delivery attempts.

Document the worker and scheduler startup process.

---

# PART L — NOTIFICATIONS AND SECURITY

## 45. Notification system

Create a persistent in-app notification centre.

Generate notifications for:

- Successful booking.
- Booking cancellation.
- Booking rescheduling.
- Examiner reassignment.
- Examination assignment.
- Upcoming examinations.
- Relevant examination lifecycle changes.
- Result publication.
- CSV export completion.
- CSV export failure.

Implement:

- Notification dropdown.
- Unread notification counter.
- Full notification history.
- Mark as read.
- Mark all as read.
- Contextual navigation where appropriate.

Notifications must be generated from actual application events.

Use Email notifications for result publication and required scheduled jobs.

Never display fake notifications or hardcoded unread counts.

## 46. Application security

Implement security consistently throughout the platform.

Mandatory requirements:

- Secure password hashing.
- Secure session