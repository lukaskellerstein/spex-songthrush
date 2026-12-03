from fastapi import FastAPI

from songthrush.common.app import create_app
from songthrush.common.config import Settings


def build(settings: Settings) -> FastAPI:
    return create_app("billing", settings)
