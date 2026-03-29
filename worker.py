from app.worker import run_worker

if __name__ == "__main__":
    import asyncio

    asyncio.run(run_worker())
