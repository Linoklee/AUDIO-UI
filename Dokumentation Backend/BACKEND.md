# AUDIO-UI Backend

The backend manages hearing-curve evaluation studies and provides the API used by the web frontend. It stores curves, study settings, participants, evaluation tasks, and submitted ratings. The application currently works with one fixed dataset.

## Study workflow

Managers sign in to create studies and view results. Each study has a title, a password, a total number of curves, a selection of methods, and a labelled integer rating scale.

The backend selects and stores the curves for each study. Participants in the same study receive the same curve collection in a fixed order. The configuration is fixed at creation. To change it, create a new study. Study and curve details are available in their respective lists.

Participants join using the study password and a pseudonymous UID, without creating a personal account. They fetch their assigned tasks with `GET /api/v1/participant/tasks`. They can submit one or more ratings in any order through `POST /api/v1/participant/ratings/batch`. Each rating contains a task ID, a score and an optional comment. The entire batch must pass ownership and scale checks. Identical retries return the saved ratings. Submitted ratings are final.

## Curve data and results

Curves consist of frequency and hearing-level points. Missing values are stored explicitly, while zero remains a valid measurement. Original curves and their method variants are linked by a shared sample identifier.

Run `python -m src.cli import-csv examples/demo_curves.csv` or `python -m src.cli import examples/demo_curves.json` inside the configured backend container. The importer registers methods from the curves, skips identical records and rejects conflicting data. The backend stores precomputed results.

Managers can view study participation counts and compare curve counts, rating counts and mean scores by method. The statistics endpoint covers the entire study. The feedback endpoint lists scores and comments for the whole study. Curve and feedback lists support pagination only.

## Technical structure

FastAPI provides the HTTP API, Pydantic defines request and response data, and SQLAlchemy handles database access. PostgreSQL is used for development, testing, and deployment. Alembic migration files record changes to the database structure. Docker Compose runs the backend and database together.

Authentication uses bearer tokens with separate manager and participant roles. Study passwords are stored as salted hashes, and session tokens are stored as hashes. Manager sessions last eight hours and participant sessions last seven days. Progress is stored in the database and can be retrieved while the participant's token remains valid. MS2 does not support token recovery. After logout, expiry or token loss, participants cannot resume under the same UID. Saved ratings remain available to the manager.
