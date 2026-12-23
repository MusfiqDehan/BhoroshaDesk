import asyncio
import signal

from app.core.logging import configure_logging
from app.services.refund_worker import run_worker_forever


async def main() -> None:
    configure_logging()
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    await run_worker_forever(stop_event)


if __name__ == "__main__":
    asyncio.run(main())
