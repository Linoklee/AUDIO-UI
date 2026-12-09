# AUDIO-UI Backend

The backend manages hearing-curve evaluation studies and provides the API used by the web frontend. It stores curves, study settings, participants, evaluation tasks, and submitted ratings. The application currently works with one fixed dataset.

## Study workflow

Managers have a separate login and can import curves and method packages, create studies, and view results. Each study has a title, a password, a total number of curves, a selection of methods, and a labelled integer rating scale.

The backend selects and stores the curves for each study. Participants in the same study receive the same curve collection in a fixed order. Once the first participant joins, the study configuration is frozen so that the evaluation conditions remain consistent.

Participants join using the study password and a pseudonymous UID, without creating a personal account. They receive their current unrated task, submit a score and an optional comment, and then continue to the next task. The backend checks task ownership, task order, and whether the score belongs to the study's rating scale. Submitted ratings cannot be changed.

## Curve data and results

Curves consist of frequency and hearing-level points. Missing values are stored explicitly, while zero remains a valid measurement. Original curves and their method variants are linked by a shared sample identifier.

Data can be imported from CSV or JSON. Method packages contain a method's name, description, and precomputed curves. Repeated imports of identical curves are skipped, and conflicting imports are rejected rather than overwriting existing data. The backend stores algorithm results; it does not execute uploaded algorithms.

Managers can view rating counts, mean scores, score distributions, and participant progress. Feedback includes individual scores and comments, with filtering by study and participant UID.

## Technical structure

FastAPI provides the HTTP API, Pydantic defines request and response data, and SQLAlchemy handles database access. PostgreSQL is used for development, testing, and deployment. Alembic migration files record changes to the database structure. Docker Compose runs the backend and database together.

Authentication uses bearer tokens with separate manager and participant roles. Study passwords are stored as salted hashes, and session tokens are stored as hashes. Manager sessions last eight hours and participant sessions last seven days. Progress is stored in the database and can be retrieved while the participant's token remains valid.

## Testing and current scope

Automated tests cover authentication, permissions, study configuration, task assignment, ratings, data imports, statistics, and preservation of data during database migrations. Tests use an isolated PostgreSQL test environment. GitHub Actions is configured to run tests, code checks, and migration checks.

The core backend workflow is implemented and available for frontend integration. Session recovery, study closing and reopening, and changes to submitted ratings are not currently supported. Further work includes completing frontend integration and browser-level testing, aligning input length validation with database limits, and handling concurrent study updates and participant registration more consistently. The curve-selection rules also need to be confirmed against the intended experimental design.
