from app.runtime import loop_factory


def pytest_asyncio_loop_factories():
    return {'application': loop_factory}
