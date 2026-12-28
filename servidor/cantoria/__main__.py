import logging
import os

import uvicorn

from .app import criar_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%d/%m %H:%M:%S")
logging.getLogger("httpx").setLevel(logging.WARNING)
uvicorn.run(criar_app(), host=os.environ.get("CANTORIA_IP", "0.0.0.0"), port=int(os.environ.get("CANTORIA_PORTA", "8420")),
            access_log=False, proxy_headers=False, timeout_graceful_shutdown=3)
