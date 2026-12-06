from __future__ import annotations

from typing import Any

APP_TITLE = "Integrated Intelligent Agent for Emergency Management"
APP_VERSION = "0.6.0"
APP_DESCRIPTION = (
    "Blocks 1-6: environment representation, symbolic knowledge, logical deduction, "
    "unification, resolution, ML/DL risk prediction, search-based allocation, "
    "action planning, and adaptation to environment changes. Interactive Swagger UI is "
    "available at `/docs`, OpenAPI JSON at `/openapi.json`, and ReDoc at `/redoc`."
)

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {"description": "The referenced patient or resource does not exist."},
    409: {"description": "The update conflicts with the current environment state."},
}

OPENAPI_TAGS: list[dict[str, Any]] = [
    {"name": "Meta", "description": "Root and health-check endpoints."},
    {"name": "Environment", "description": "Load and inspect the emergency environment state."},
    {"name": "Knowledge", "description": "Inspect and extend the symbolic knowledge base."},
    {"name": "Patients", "description": "Add and update patients in the simulated department."},
    {"name": "Resources", "description": "Add staff, beds, equipment, and update availability."},
    {"name": "Assignments", "description": "Create and remove patient-resource assignments."},
    {"name": "Reasoning", "description": "Run deduction, unification, and resolution queries."},
    {
        "name": "Learning",
        "description": "Train, evaluate, and run Block 3 ML/DL risk prediction models.",
    },
    {
        "name": "Search",
        "description": "Allocate scarce emergency resources using UCS and A* search.",
    },
    {
        "name": "Planning",
        "description": "Generate and validate ordered action plans from selected allocations.",
    },
    {
        "name": "Adaptation",
        "description": "Detect environment changes and rerun reasoning/search/planning.",
    },
]
