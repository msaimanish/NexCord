from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.agent.graph import get_graph
from backend.config import settings
from backend.routers import (
    agent,
    audit,
    equipment,
    events,
    incidents,
    operational_observations,
    people,
    plans,
    reservations,
    rooms,
    vendors,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_graph()  # creates the checkpoint tables before the first request needs them
    yield


app = FastAPI(
    lifespan=lifespan,
    title="NexCord API",
    description="A human-in-the-loop incident commander for live events.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (
    agent,
    audit,
    equipment,
    events,
    incidents,
    operational_observations,
    people,
    plans,
    reservations,
    rooms,
    vendors,
):
    app.include_router(module.router, prefix="/api/v1")


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "nexcord-api"}
